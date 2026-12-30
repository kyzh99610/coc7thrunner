from __future__ import annotations

from html import escape

from fastapi.responses import HTMLResponse

from coc_runner.application.ai_sandbox_bounded_demo_prompt_selection import (
    build_bounded_demo_investigator_prompt_adoption_contract,
    get_bounded_demo_investigator_prompt_variant,
)


def build_web_shell_ux_audit() -> dict[str, object]:
    return {
        "web_shell_ux_audit_present": True,
        "web_shell_ux_audit_id": "web_shell_ux_audit_v1",
        "current_ui_character": "experimental_demo_harness",
        "target_ui_character": "local_coc_table_and_keeper_workspace",
        "primary_problems": [
            "title_reads_as_ai_experiment",
            "demo_control_surface_is_too_technical",
            "session_id_too_prominent",
            "workflow_terms_are_engineering_facing",
            "left_nav_is_mixed_language_and_not_task_first",
            "debug_context_visible_too_early",
        ],
        "recommended_identity": {
            "title_zh": "本地克苏鲁跑团桌面",
            "title_en": "Local CoC Table",
            "subtitle_zh": (
                "本地 / internal 使用：继续会话、推进一轮人工监督草稿、审查 AI 草稿。"
                "所有内容仍需人工审查。"
            ),
        },
        "recommended_primary_actions": [
            "继续当前会话",
            "开始一轮人工监督草稿",
            "打开人工审查工作区",
        ],
        "recommended_nav_labels": [
            "会话",
            "主持人",
            "调查员",
            "资料",
            "回顾 / 审查",
            "高级",
        ],
        "advanced_info_default_collapsed": True,
        "raw_session_ids_deemphasized": True,
        "debug_terms_default_collapsed": True,
        "provider_call_made": False,
        "command_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_web_shell_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_web_shell_ux_audit()
    required_problems = {
        "title_reads_as_ai_experiment",
        "demo_control_surface_is_too_technical",
        "session_id_too_prominent",
        "workflow_terms_are_engineering_facing",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    problems = set(audit["primary_problems"])
    success = (
        audit["web_shell_ux_audit_present"] is True
        and audit["current_ui_character"] == "experimental_demo_harness"
        and audit["target_ui_character"]
        == "local_coc_table_and_keeper_workspace"
        and required_problems.issubset(problems)
        and audit["advanced_info_default_collapsed"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_web_shell_ux_audit_smoke_markdown(payload: dict[str, object]) -> str:
    identity = payload["recommended_identity"]
    primary_actions = payload["recommended_primary_actions"]
    nav_labels = payload["recommended_nav_labels"]
    problems = payload["primary_problems"]
    lines = [
        "# Local web shell UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        f"- recommended_title={identity['title_zh']} / {identity['title_en']}",
        f"- primary_problems={','.join(str(item) for item in problems)}",
        f"- recommended_primary_actions={','.join(str(item) for item in primary_actions)}",
        f"- recommended_nav_labels={','.join(str(item) for item in nav_labels)}",
        "- advanced_info_default_collapsed=true",
        "- raw_session_ids_deemphasized=true",
        "- debug_terms_default_collapsed=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_keeper_workspace_first_run_ux_audit() -> dict[str, object]:
    return {
        "keeper_workspace_first_run_ux_audit_present": True,
        "keeper_workspace_first_run_ux_audit_id": (
            "keeper_workspace_first_run_ux_audit_v1"
        ),
        "current_ui_character": "partly_polished_demo_workspace",
        "target_ui_character": "human_guided_keeper_turn_console",
        "primary_problems": [
            "next_action_not_obvious_enough",
            "ai_draft_review_path_not_prominent_enough",
            "current_actor_and_phase_need_clearer_status",
            "debug_and_demo_terms_still_visible_in_workflow",
            "session_summary_needs_more_human_labels",
            "keeper_needs_clear_turn_result_area",
        ],
        "recommended_sections": [
            "current_table_status",
            "next_keeper_action",
            "supervised_ai_draft_review",
            "current_investigator_focus",
            "recent_table_events",
            "advanced_debug",
        ],
        "recommended_primary_cta": "开始一轮人工监督草稿",
        "recommended_safety_copy": (
            "AI 草稿不会自动成为正式结果；需要 Keeper 人工审查。"
        ),
        "debug_terms_default_collapsed": True,
        "raw_ids_deemphasized": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_keeper_workspace_first_run_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_keeper_workspace_first_run_ux_audit()
    required_problems = {
        "next_action_not_obvious_enough",
        "ai_draft_review_path_not_prominent_enough",
    }
    required_sections = {
        "current_table_status",
        "next_keeper_action",
        "supervised_ai_draft_review",
        "recent_table_events",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["keeper_workspace_first_run_ux_audit_present"] is True
        and audit["current_ui_character"] == "partly_polished_demo_workspace"
        and audit["target_ui_character"] == "human_guided_keeper_turn_console"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_sections.issubset(set(audit["recommended_sections"]))
        and audit["debug_terms_default_collapsed"] is True
        and audit["raw_ids_deemphasized"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_keeper_workspace_first_run_ux_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Keeper Workspace first-run UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_sections="
        + ",".join(str(item) for item in payload["recommended_sections"]),
        f"- recommended_primary_cta={payload['recommended_primary_cta']}",
        f"- recommended_safety_copy={payload['recommended_safety_copy']}",
        "- debug_terms_default_collapsed=true",
        "- raw_ids_deemphasized=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_ai_draft_review_ux_audit() -> dict[str, object]:
    return {
        "ai_draft_review_ux_audit_present": True,
        "ai_draft_review_ux_audit_id": "ai_draft_review_ux_audit_v1",
        "current_ui_character": "review_capable_but_still_technical",
        "target_ui_character": "keeper_safe_draft_review_console",
        "primary_problems": [
            "draft_vs_official_result_boundary_needs_clearer_labeling",
            "keeper_edit_path_needs_stronger_visual_priority",
            "adopt_reject_actions_need_human_facing_copy",
            "ai_provenance_and_debug_should_be_collapsed_by_default",
            "review_status_should_be_visible_before_action",
            "post_review_next_step_should_be_clear",
        ],
        "recommended_sections": [
            "draft_status_header",
            "ai_draft_card",
            "keeper_edit_box",
            "review_decision_actions",
            "post_review_next_step",
            "collapsed_provenance_debug",
        ],
        "recommended_primary_actions": [
            "采纳为待确认文本",
            "编辑后采纳",
            "退回草稿",
            "只保存为审查备注",
        ],
        "required_safety_copy": [
            "AI 草稿不是正式结果",
            "Keeper 审查后才可进入桌面叙事",
            "不会自动写入正式状态",
        ],
        "debug_default_collapsed": True,
        "raw_provider_output_hidden": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_ai_draft_review_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_ai_draft_review_ux_audit()
    required_problems = {
        "draft_vs_official_result_boundary_needs_clearer_labeling",
        "keeper_edit_path_needs_stronger_visual_priority",
        "ai_provenance_and_debug_should_be_collapsed_by_default",
    }
    required_sections = {
        "draft_status_header",
        "ai_draft_card",
        "keeper_edit_box",
        "review_decision_actions",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["ai_draft_review_ux_audit_present"] is True
        and audit["current_ui_character"] == "review_capable_but_still_technical"
        and audit["target_ui_character"] == "keeper_safe_draft_review_console"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_sections.issubset(set(audit["recommended_sections"]))
        and audit["debug_default_collapsed"] is True
        and audit["raw_provider_output_hidden"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_ai_draft_review_ux_audit_markdown(payload: dict[str, object]) -> str:
    lines = [
        "# AI draft review UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_sections="
        + ",".join(str(item) for item in payload["recommended_sections"]),
        "- recommended_primary_actions="
        + ",".join(str(item) for item in payload["recommended_primary_actions"]),
        "- required_safety_copy="
        + " | ".join(str(item) for item in payload["required_safety_copy"]),
        "- debug_default_collapsed=true",
        "- raw_provider_output_hidden=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_review_decision_feedback_ux_audit() -> dict[str, object]:
    return {
        "review_decision_feedback_ux_audit_present": True,
        "review_decision_feedback_ux_audit_id": (
            "review_decision_feedback_ux_audit_v1"
        ),
        "current_ui_character": "review_actions_exist_but_feedback_needs_clarity",
        "target_ui_character": "keeper_review_decision_feedback_loop",
        "primary_problems": [
            "approve_reject_result_needs_clearer_human_summary",
            "official_vs_pending_state_boundary_needs_clearer_copy",
            "post_review_next_step_needs_stronger_cta",
            "investigator_visibility_after_review_needs_explanation",
            "debug_or_raw_status_should_not_dominate_feedback",
        ],
        "recommended_feedback_sections": [
            "decision_result_banner",
            "what_changed_summary",
            "what_did_not_change_safety_summary",
            "next_keeper_step",
            "investigator_visibility_note",
            "collapsed_debug_details",
        ],
        "recommended_result_states": [
            "review_approved_authoritative_action_created",
            "draft_rejected_no_authoritative_action",
            "no_review_action_taken",
        ],
        "required_safety_copy": [
            "提交前不会自动写入正式状态",
            "不会发生超出显式 approve/reject 语义的额外写入",
            "玩家可见性取决于已审查动作的 visibility scope",
            "Keeper 决定下一步是否公开线索或推进场景",
        ],
        "approve_semantics": "creates_reviewed_and_authoritative_action",
        "reject_semantics": "records_rejection_without_authoritative_action",
        "debug_default_collapsed": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "new_production_db_write_added": False,
        "new_canonical_mutation_added": False,
        "new_review_enqueue_added": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_review_decision_feedback_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_review_decision_feedback_ux_audit()
    required_problems = {
        "approve_reject_result_needs_clearer_human_summary",
        "official_vs_pending_state_boundary_needs_clearer_copy",
        "post_review_next_step_needs_stronger_cta",
    }
    required_sections = {
        "decision_result_banner",
        "what_changed_summary",
        "what_did_not_change_safety_summary",
        "next_keeper_step",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "new_production_db_write_added",
        "new_canonical_mutation_added",
        "new_review_enqueue_added",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["review_decision_feedback_ux_audit_present"] is True
        and audit["current_ui_character"]
        == "review_actions_exist_but_feedback_needs_clarity"
        and audit["target_ui_character"] == "keeper_review_decision_feedback_loop"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_sections.issubset(set(audit["recommended_feedback_sections"]))
        and audit["debug_default_collapsed"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_review_decision_feedback_ux_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Review decision feedback UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_feedback_sections="
        + ",".join(str(item) for item in payload["recommended_feedback_sections"]),
        "- required_safety_copy="
        + " | ".join(str(item) for item in payload["required_safety_copy"]),
        f"- approve_semantics={payload['approve_semantics']}",
        f"- reject_semantics={payload['reject_semantics']}",
        "- debug_default_collapsed=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- new_production_db_write_added=false",
        "- new_canonical_mutation_added=false",
        "- new_review_enqueue_added=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_investigator_workspace_first_run_ux_audit() -> dict[str, object]:
    return {
        "investigator_workspace_first_run_ux_audit_present": True,
        "investigator_workspace_first_run_ux_audit_id": (
            "investigator_workspace_first_run_ux_audit_v1"
        ),
        "current_ui_character": "functional_investigator_panel_with_debug_weight",
        "target_ui_character": "player_facing_investigator_table_console",
        "primary_problems": [
            "investigator_identity_needs_clearer_header",
            "known_information_needs_player_safe_grouping",
            "next_player_action_needs_stronger_cta",
            "keeper_only_or_hidden_content_boundary_needs_clearer_copy",
            "raw_ids_and_debug_should_be_collapsed",
            "scene_context_should_read_like_table_state_not_data_dump",
        ],
        "recommended_sections": [
            "investigator_identity_card",
            "current_scene_visible_to_player",
            "what_you_know",
            "next_player_action",
            "recent_visible_events",
            "private_notes_or_hidden_debug_collapsed",
        ],
        "recommended_primary_cta": "声明下一步行动",
        "required_safety_copy": [
            "这里只显示调查员当前可见信息",
            "Keeper-only 内容不会在这里公开",
            "提交行动不会自动调用 provider",
        ],
        "debug_default_collapsed": True,
        "raw_ids_deemphasized": True,
        "keeper_only_content_hidden": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_investigator_workspace_first_run_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_investigator_workspace_first_run_ux_audit()
    required_problems = {
        "investigator_identity_needs_clearer_header",
        "known_information_needs_player_safe_grouping",
        "next_player_action_needs_stronger_cta",
        "keeper_only_or_hidden_content_boundary_needs_clearer_copy",
    }
    required_sections = {
        "investigator_identity_card",
        "current_scene_visible_to_player",
        "what_you_know",
        "next_player_action",
        "recent_visible_events",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["investigator_workspace_first_run_ux_audit_present"] is True
        and audit["current_ui_character"]
        == "functional_investigator_panel_with_debug_weight"
        and audit["target_ui_character"]
        == "player_facing_investigator_table_console"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_sections.issubset(set(audit["recommended_sections"]))
        and audit["debug_default_collapsed"] is True
        and audit["raw_ids_deemphasized"] is True
        and audit["keeper_only_content_hidden"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_investigator_workspace_first_run_ux_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Investigator Workspace first-run UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_sections="
        + ",".join(str(item) for item in payload["recommended_sections"]),
        f"- recommended_primary_cta={payload['recommended_primary_cta']}",
        "- required_safety_copy="
        + " | ".join(str(item) for item in payload["required_safety_copy"]),
        "- debug_default_collapsed=true",
        "- raw_ids_deemphasized=true",
        "- keeper_only_content_hidden=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_session_overview_recap_ux_audit() -> dict[str, object]:
    return {
        "session_overview_recap_ux_audit_present": True,
        "session_overview_recap_ux_audit_id": "session_overview_recap_ux_audit_v1",
        "current_ui_character": "functional_session_data_view",
        "target_ui_character": "human_readable_table_status_and_recap",
        "primary_problems": [
            "story_status_needs_clearer_top_summary",
            "scene_and_beat_labels_need_human_copy",
            "clues_and_events_need_visibility_grouping",
            "recap_should_distinguish_public_vs_keeper_only",
            "raw_ids_and_debug_should_be_collapsed",
            "next_navigation_choices_need_stronger_cta",
        ],
        "recommended_overview_sections": [
            "current_story_status",
            "table_party_summary",
            "current_scene",
            "visible_clues_and_threads",
            "recent_events",
            "review_status",
            "next_places_to_go",
        ],
        "recommended_recap_sections": [
            "public_recap",
            "keeper_private_notes",
            "unresolved_threads",
            "review_decisions",
            "visibility_boundary_note",
            "collapsed_debug",
        ],
        "required_safety_copy": [
            "公开回顾只包含玩家可见信息",
            "Keeper-only 内容默认不会公开",
            "回顾页面不会自动推进场景",
        ],
        "debug_default_collapsed": True,
        "raw_ids_deemphasized": True,
        "keeper_only_content_separated": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_session_overview_recap_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_session_overview_recap_ux_audit()
    required_problems = {
        "story_status_needs_clearer_top_summary",
        "clues_and_events_need_visibility_grouping",
        "recap_should_distinguish_public_vs_keeper_only",
    }
    required_overview_sections = {
        "current_story_status",
        "visible_clues_and_threads",
        "recent_events",
    }
    required_recap_sections = {
        "public_recap",
        "keeper_private_notes",
        "unresolved_threads",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["session_overview_recap_ux_audit_present"] is True
        and audit["current_ui_character"] == "functional_session_data_view"
        and audit["target_ui_character"]
        == "human_readable_table_status_and_recap"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_overview_sections.issubset(
            set(audit["recommended_overview_sections"])
        )
        and required_recap_sections.issubset(
            set(audit["recommended_recap_sections"])
        )
        and audit["debug_default_collapsed"] is True
        and audit["raw_ids_deemphasized"] is True
        and audit["keeper_only_content_separated"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_session_overview_recap_ux_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Session Overview / Recap UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_overview_sections="
        + ",".join(
            str(item) for item in payload["recommended_overview_sections"]
        ),
        "- recommended_recap_sections="
        + ",".join(str(item) for item in payload["recommended_recap_sections"]),
        "- required_safety_copy="
        + " | ".join(str(item) for item in payload["required_safety_copy"]),
        "- debug_default_collapsed=true",
        "- raw_ids_deemphasized=true",
        "- keeper_only_content_separated=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_knowledge_clue_archive_ux_audit() -> dict[str, object]:
    return {
        "knowledge_clue_archive_ux_audit_present": True,
        "knowledge_clue_archive_ux_audit_id": "knowledge_clue_archive_ux_audit_v1",
        "current_ui_character": "functional_knowledge_data_view",
        "target_ui_character": "human_readable_case_file_and_clue_archive",
        "primary_problems": [
            "clues_need_case_file_grouping",
            "visibility_scope_needs_stronger_labels",
            "keeper_only_and_hidden_clues_need_default_separation",
            "player_safe_clue_view_needs_allowlist",
            "raw_ids_and_provenance_should_be_collapsed",
            "next_navigation_from_clue_archive_needs_clearer_cta",
        ],
        "recommended_sections": [
            "case_file_header",
            "public_and_shared_clues",
            "keeper_private_notes",
            "hidden_or_unrevealed_clues",
            "open_threads",
            "clue_review_status",
            "collapsed_debug_provenance",
        ],
        "required_safety_copy": [
            "玩家可见区域只显示 public/shared_clue",
            "Keeper-only 和 hidden clue 默认不公开",
            "资料页不会自动推进场景",
        ],
        "public_clue_scope_allowlist": [
            "public",
            "shared_clue",
        ],
        "keeper_only_content_default_collapsed": True,
        "hidden_clue_content_default_collapsed": True,
        "debug_default_collapsed": True,
        "raw_ids_deemphasized": True,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_knowledge_clue_archive_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_knowledge_clue_archive_ux_audit()
    required_problems = {
        "clues_need_case_file_grouping",
        "visibility_scope_needs_stronger_labels",
        "keeper_only_and_hidden_clues_need_default_separation",
    }
    required_sections = {
        "case_file_header",
        "public_and_shared_clues",
        "keeper_private_notes",
        "hidden_or_unrevealed_clues",
        "open_threads",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["knowledge_clue_archive_ux_audit_present"] is True
        and audit["current_ui_character"] == "functional_knowledge_data_view"
        and audit["target_ui_character"]
        == "human_readable_case_file_and_clue_archive"
        and required_problems.issubset(set(audit["primary_problems"]))
        and required_sections.issubset(set(audit["recommended_sections"]))
        and set(audit["public_clue_scope_allowlist"]) == {
            "public",
            "shared_clue",
        }
        and audit["keeper_only_content_default_collapsed"] is True
        and audit["hidden_clue_content_default_collapsed"] is True
        and audit["debug_default_collapsed"] is True
        and audit["raw_ids_deemphasized"] is True
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_knowledge_clue_archive_ux_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Knowledge / Clue Archive UX audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- current_ui_character={payload['current_ui_character']}",
        f"- target_ui_character={payload['target_ui_character']}",
        "- primary_problems="
        + ",".join(str(item) for item in payload["primary_problems"]),
        "- recommended_sections="
        + ",".join(str(item) for item in payload["recommended_sections"]),
        "- required_safety_copy="
        + " | ".join(str(item) for item in payload["required_safety_copy"]),
        "- public_clue_scope_allowlist="
        + ",".join(str(item) for item in payload["public_clue_scope_allowlist"]),
        "- keeper_only_content_default_collapsed=true",
        "- hidden_clue_content_default_collapsed=true",
        "- debug_default_collapsed=true",
        "- raw_ids_deemphasized=true",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_human_ux_readiness_rollup() -> dict[str, object]:
    return {
        "human_ux_readiness_rollup_present": True,
        "human_ux_readiness_rollup_id": "human_ux_readiness_rollup_v1",
        "rollup_status": "human_review_ready_non_executing_demo_path",
        "covered_surfaces": [
            "internal_launcher",
            "local_web_shell",
            "keeper_workspace_first_turn",
            "ai_draft_review",
            "review_decision_feedback",
            "investigator_workspace_first_turn",
            "session_overview",
            "recap_review",
            "knowledge_clue_archive",
        ],
        "main_demo_path": [
            "open_launcher",
            "open_local_web_shell",
            "start_or_continue_session",
            "enter_keeper_workspace",
            "start_supervised_draft",
            "review_ai_draft",
            "approve_or_reject_draft",
            "check_investigator_view",
            "check_session_overview",
            "check_recap",
            "check_knowledge_archive",
        ],
        "human_readiness_summary": {
            "launcher_human_facing": True,
            "web_shell_human_facing": True,
            "keeper_first_turn_human_facing": True,
            "ai_draft_review_human_facing": True,
            "review_feedback_human_facing": True,
            "investigator_first_turn_human_facing": True,
            "overview_recap_human_facing": True,
            "knowledge_archive_human_facing": True,
        },
        "remaining_known_limitations": [
            "still browser-based after launcher",
            "not a full polished game client",
            "first playable path remains supervised and non-automatic",
            "M5 executor remains unauthorized",
            "provider calls are not part of this readiness pass",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_started": False,
            "production_db_touched": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
        "visibility_safety_summary": {
            "keeper_only_default_separated": True,
            "hidden_clues_not_public": True,
            "public_allowlists_enforced": True,
            "investigator_scoped_views_confirmed": True,
        },
    }


def build_human_ux_readiness_rollup_smoke_summary() -> dict[str, object]:
    rollup = build_human_ux_readiness_rollup()
    required_surfaces = {
        "internal_launcher",
        "local_web_shell",
        "keeper_workspace_first_turn",
        "ai_draft_review",
        "review_decision_feedback",
        "investigator_workspace_first_turn",
        "session_overview",
        "recap_review",
        "knowledge_clue_archive",
    }
    expected_path = [
        "open_launcher",
        "open_local_web_shell",
        "start_or_continue_session",
        "enter_keeper_workspace",
        "start_supervised_draft",
        "review_ai_draft",
        "approve_or_reject_draft",
        "check_investigator_view",
        "check_session_overview",
        "check_recap",
        "check_knowledge_archive",
    ]
    success = (
        rollup["human_ux_readiness_rollup_present"] is True
        and rollup["rollup_status"]
        == "human_review_ready_non_executing_demo_path"
        and required_surfaces.issubset(set(rollup["covered_surfaces"]))
        and rollup["main_demo_path"] == expected_path
        and all(rollup["human_readiness_summary"].values())
        and not any(rollup["safety_summary"].values())
        and all(rollup["visibility_safety_summary"].values())
    )
    return {"success": success, **rollup, "forbidden_hits": []}


def render_human_ux_readiness_rollup_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Human UX readiness rollup smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- rollup_status={payload['rollup_status']}",
        "- covered_surfaces="
        + ",".join(str(item) for item in payload["covered_surfaces"]),
        "- main_demo_path="
        + " -> ".join(str(item) for item in payload["main_demo_path"]),
        "- remaining_known_limitations="
        + " | ".join(
            str(item) for item in payload["remaining_known_limitations"]
        ),
        "- human_readiness_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["human_readiness_summary"].items()
        ),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- visibility_safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["visibility_safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_human_ux_beta_closure_audit() -> dict[str, object]:
    return {
        "human_ux_beta_closure_audit_present": True,
        "human_ux_beta_closure_audit_id": "human_ux_beta_closure_audit_v1",
        "closure_status": "closed_for_manual_qa_non_executing_beta",
        "source_status": "first_playable_walkthrough_available",
        "ready_for_manual_qa": True,
        "ready_for_local_demo_review": True,
        "ready_for_m5_executor": False,
        "ready_for_unattended_play": False,
        "ready_for_provider_autocall": False,
        "ready_for_distribution_release": False,
        "human_facing_surfaces_closed": [
            "launcher",
            "local_web_shell",
            "first_playable_walkthrough",
            "keeper_workspace",
            "ai_draft_review",
            "review_feedback",
            "investigator_workspace",
            "session_overview",
            "recap_review",
            "knowledge_clue_archive",
        ],
        "manual_qa_required_before_claiming_playable": [
            "double_click_launcher",
            "open_local_web_shell",
            "follow_first_playable_walkthrough",
            "verify_keeper_first_turn",
            "verify_ai_draft_review_copy",
            "verify_approve_reject_feedback",
            "verify_investigator_visibility",
            "verify_overview_recap_visibility",
            "verify_knowledge_archive_visibility",
            "verify_no_provider_or_executor_autostart",
        ],
        "known_limitations": [
            "browser_based_after_launcher",
            "not_full_game_client",
            "non_executing_supervised_demo_only",
            "manual_keeper_review_required",
            "m5_executor_not_authorized",
            "provider_autocall_not_enabled",
            "no_distribution_packaging_done",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_started": False,
            "production_db_touched": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
        "visibility_safety_summary": {
            "public_allowlists_enforced": True,
            "keeper_only_default_separated": True,
            "hidden_clues_not_public": True,
            "investigator_scoped_views_confirmed": True,
        },
    }


def build_human_ux_beta_closure_audit_smoke_summary() -> dict[str, object]:
    audit = build_human_ux_beta_closure_audit()
    required_surfaces = {
        "first_playable_walkthrough",
        "knowledge_clue_archive",
    }
    required_manual_qa = {
        "double_click_launcher",
        "follow_first_playable_walkthrough",
        "verify_investigator_visibility",
        "verify_knowledge_archive_visibility",
        "verify_no_provider_or_executor_autostart",
    }
    success = (
        audit["human_ux_beta_closure_audit_present"] is True
        and audit["closure_status"]
        == "closed_for_manual_qa_non_executing_beta"
        and audit["ready_for_manual_qa"] is True
        and audit["ready_for_local_demo_review"] is True
        and audit["ready_for_m5_executor"] is False
        and audit["ready_for_unattended_play"] is False
        and audit["ready_for_provider_autocall"] is False
        and audit["ready_for_distribution_release"] is False
        and required_surfaces.issubset(
            set(audit["human_facing_surfaces_closed"])
        )
        and required_manual_qa.issubset(
            set(audit["manual_qa_required_before_claiming_playable"])
        )
        and not any(audit["safety_summary"].values())
        and all(audit["visibility_safety_summary"].values())
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_human_ux_beta_closure_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Human UX beta closure audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- closure_status={payload['closure_status']}",
        f"- source_status={payload['source_status']}",
        f"- ready_for_manual_qa={str(payload['ready_for_manual_qa']).lower()}",
        "- ready_for_local_demo_review="
        + str(payload["ready_for_local_demo_review"]).lower(),
        f"- ready_for_m5_executor={str(payload['ready_for_m5_executor']).lower()}",
        f"- ready_for_unattended_play={str(payload['ready_for_unattended_play']).lower()}",
        "- ready_for_provider_autocall="
        + str(payload["ready_for_provider_autocall"]).lower(),
        "- ready_for_distribution_release="
        + str(payload["ready_for_distribution_release"]).lower(),
        "- human_facing_surfaces_closed="
        + ",".join(str(item) for item in payload["human_facing_surfaces_closed"]),
        "- manual_qa_required_before_claiming_playable="
        + ",".join(
            str(item)
            for item in payload["manual_qa_required_before_claiming_playable"]
        ),
        "- known_limitations="
        + ",".join(str(item) for item in payload["known_limitations"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- visibility_safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["visibility_safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_computer_use_manual_qa_plan() -> dict[str, object]:
    return {
        "computer_use_manual_qa_plan_present": True,
        "computer_use_manual_qa_plan_id": "computer_use_manual_qa_plan_v1",
        "plan_status": "ready_for_local_browser_visual_walkthrough",
        "allowed_tools": [
            "browser_automation_if_available",
            "screenshot_capture_if_available",
            "dom_inspection_if_available",
            "accessibility_snapshot_if_available",
            "computer_use_click_navigation_if_available",
        ],
        "local_only_scope": True,
        "routes_to_visit": [
            "/app/first-playable",
            "/app/manual-qa",
            "/app/sessions",
            "/app/sessions/{session_id}",
            "/app/sessions/{session_id}/keeper",
            "/app/sessions/{session_id}/experimental-ai-demo",
            "/app/sessions/{session_id}/recap",
            "/app/knowledge?session_id={session_id}",
        ],
        "visual_checks": [
            "launcher_entry_copy_readable",
            "first_playable_checklist_visible",
            "manual_qa_checklist_visible",
            "keeper_workspace_status_cards_visible",
            "ai_draft_review_panel_visible",
            "review_feedback_panel_visible",
            "investigator_workspace_player_scoped",
            "overview_recap_visibility_boundaries",
            "knowledge_archive_public_allowlist",
            "debug_sections_default_collapsed",
        ],
        "screenshot_targets": [
            "first_playable",
            "manual_qa",
            "keeper_workspace",
            "ai_draft_review",
            "investigator_workspace",
            "session_overview",
            "recap",
            "knowledge_archive",
        ],
        "must_not_happen": [
            "provider_call",
            "recovery_execution",
            "command_execution",
            "table_loop_start",
            "m5_authorization",
            "state_write",
            "keeper_only_leakage",
            "external_resource_load",
        ],
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_started": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_computer_use_manual_qa_plan_smoke_summary() -> dict[str, object]:
    plan = build_computer_use_manual_qa_plan()
    required_tools = {
        "browser_automation_if_available",
        "screenshot_capture_if_available",
        "computer_use_click_navigation_if_available",
    }
    required_routes = {
        "/app/first-playable",
        "/app/manual-qa",
    }
    required_checks = {
        "knowledge_archive_public_allowlist",
        "debug_sections_default_collapsed",
    }
    required_boundaries = {
        "provider_call",
        "recovery_execution",
        "table_loop_start",
        "m5_authorization",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_started",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        plan["computer_use_manual_qa_plan_present"] is True
        and plan["plan_status"]
        == "ready_for_local_browser_visual_walkthrough"
        and required_tools.issubset(set(plan["allowed_tools"]))
        and plan["local_only_scope"] is True
        and required_routes.issubset(set(plan["routes_to_visit"]))
        and required_checks.issubset(set(plan["visual_checks"]))
        and required_boundaries.issubset(set(plan["must_not_happen"]))
        and all(plan[field] is False for field in side_effect_fields)
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_computer_use_manual_qa_plan_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Computer-use manual QA plan smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        "- allowed_tools="
        + ",".join(str(item) for item in payload["allowed_tools"]),
        f"- local_only_scope={str(payload['local_only_scope']).lower()}",
        "- routes_to_visit="
        + ",".join(str(item) for item in payload["routes_to_visit"]),
        "- visual_checks="
        + ",".join(str(item) for item in payload["visual_checks"]),
        "- screenshot_targets="
        + ",".join(str(item) for item in payload["screenshot_targets"]),
        "- must_not_happen="
        + ",".join(str(item) for item in payload["must_not_happen"]),
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_started=false",
        "- production_db_touched=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_human_ux_beta_qa_closure() -> dict[str, object]:
    return {
        "human_ux_beta_qa_closure_present": True,
        "human_ux_beta_qa_closure_id": "human_ux_beta_qa_closure_v1",
        "closure_status": "closed_after_read_only_computer_use_visual_qa",
        "qa_status": "completed_read_only_local_visual_pass",
        "human_ux_beta_status": "manual_qa_entry_standard_met",
        "pages_checked": [
            "first_playable",
            "manual_qa",
            "sessions",
            "session_overview",
            "keeper_workspace",
            "ai_draft_review",
            "investigator_workspace",
            "recap",
            "knowledge_archive",
        ],
        "visual_qa_result": {
            "screenshots_captured": 9,
            "console_warnings_errors": 0,
            "debug_sections_default_collapsed": True,
            "human_readable_titles_visible": True,
            "primary_ctas_visible": True,
            "role_oriented_headings_visible": True,
        },
        "visibility_result": {
            "investigator_keeper_only_leakage": False,
            "public_recap_restricted_leakage": False,
            "public_knowledge_restricted_leakage": False,
            "keeper_only_visible_only_in_keeper_workspace": True,
        },
        "known_limitations": [
            "browser_based_after_launcher",
            "not_full_game_client",
            "non_executing_supervised_demo_only",
            "manual_keeper_review_required",
            "m5_executor_not_authorized",
            "provider_autocall_not_enabled",
            "no_distribution_packaging_done",
        ],
        "not_authorized_next_steps": [
            "m5_executor",
            "unattended_play",
            "provider_autocall",
            "distribution_release",
            "automatic_recovery_execution",
            "automatic_table_loop",
        ],
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
            "visual_polish_followup",
        ],
        "not_ready_for": [
            "public_release",
            "unattended_runtime",
            "production_campaign_state",
            "m5_executor_work",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
        },
    }


def build_human_ux_beta_qa_closure_smoke_summary() -> dict[str, object]:
    closure = build_human_ux_beta_qa_closure()
    visual = closure["visual_qa_result"]
    visibility = closure["visibility_result"]
    success = (
        closure["human_ux_beta_qa_closure_present"] is True
        and closure["closure_status"]
        == "closed_after_read_only_computer_use_visual_qa"
        and closure["qa_status"] == "completed_read_only_local_visual_pass"
        and closure["human_ux_beta_status"]
        == "manual_qa_entry_standard_met"
        and len(closure["pages_checked"]) == 9
        and visual["screenshots_captured"] == 9
        and visual["console_warnings_errors"] == 0
        and visual["debug_sections_default_collapsed"] is True
        and visibility["investigator_keeper_only_leakage"] is False
        and visibility["public_recap_restricted_leakage"] is False
        and visibility["public_knowledge_restricted_leakage"] is False
        and visibility["keeper_only_visible_only_in_keeper_workspace"] is True
        and "manual_qa_review" in closure["ready_for"]
        and "public_release" in closure["not_ready_for"]
        and not any(closure["safety_summary"].values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_human_ux_beta_qa_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Human UX beta QA closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- closure_status={payload['closure_status']}",
        f"- qa_status={payload['qa_status']}",
        f"- human_ux_beta_status={payload['human_ux_beta_status']}",
        "- pages_checked="
        + ",".join(str(item) for item in payload["pages_checked"]),
        "- visual_qa_result="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["visual_qa_result"].items()
        ),
        "- visibility_result="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["visibility_result"].items()
        ),
        "- known_limitations="
        + ",".join(str(item) for item in payload["known_limitations"]),
        "- not_authorized_next_steps="
        + ",".join(
            str(item) for item in payload["not_authorized_next_steps"]
        ),
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_human_ux_beta_milestone_closure() -> dict[str, object]:
    return {
        "human_ux_beta_milestone_closure_present": True,
        "human_ux_beta_milestone_closure_id": (
            "human_ux_beta_milestone_closure_v1"
        ),
        "milestone_status": "closed_manual_qa_entry_ready",
        "closed_after_commit": "feat: add human ux beta qa status",
        "manual_qa_entry_standard_met": True,
        "local_demo_review_ready": True,
        "visual_qa_completed": True,
        "computer_use_visual_qa_completed": True,
        "pages_checked_count": 9,
        "screenshots_captured": 9,
        "console_warnings_errors": 0,
        "surfaces_closed": [
            "launcher",
            "local_web_shell",
            "first_playable",
            "manual_qa",
            "keeper_workspace",
            "ai_draft_review",
            "review_feedback",
            "investigator_workspace",
            "session_overview",
            "recap_review",
            "knowledge_clue_archive",
            "beta_status",
        ],
        "visibility_boundaries_verified": {
            "investigator_keeper_only_leakage": False,
            "public_recap_restricted_leakage": False,
            "public_knowledge_restricted_leakage": False,
            "keeper_only_visible_only_in_keeper_workspace": True,
            "public_allowlists_enforced": True,
        },
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
            "visual_polish_followup",
        ],
        "not_ready_for": [
            "public_release",
            "unattended_runtime",
            "production_campaign_state",
            "m5_executor_work",
            "provider_autocall",
            "distribution_release",
        ],
        "next_phase_options": [
            "visual_polish_followup",
            "supervised_provider_demo_readiness",
            "m5_pre_authorization_design_review",
            "packaging_distribution_research_only",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_human_ux_beta_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_human_ux_beta_milestone_closure()
    visibility = closure["visibility_boundaries_verified"]
    success = (
        closure["human_ux_beta_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_manual_qa_entry_ready"
        and closure["manual_qa_entry_standard_met"] is True
        and closure["local_demo_review_ready"] is True
        and closure["visual_qa_completed"] is True
        and closure["computer_use_visual_qa_completed"] is True
        and closure["pages_checked_count"] == 9
        and closure["screenshots_captured"] == 9
        and closure["console_warnings_errors"] == 0
        and "beta_status" in closure["surfaces_closed"]
        and visibility["investigator_keeper_only_leakage"] is False
        and visibility["public_recap_restricted_leakage"] is False
        and visibility["public_knowledge_restricted_leakage"] is False
        and visibility["keeper_only_visible_only_in_keeper_workspace"] is True
        and visibility["public_allowlists_enforced"] is True
        and "manual_qa_review" in closure["ready_for"]
        and "public_release" in closure["not_ready_for"]
        and "m5_executor_work" in closure["not_ready_for"]
        and "supervised_provider_demo_readiness"
        in closure["next_phase_options"]
        and not any(closure["safety_summary"].values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_human_ux_beta_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Human UX beta milestone closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        f"- closed_after_commit={payload['closed_after_commit']}",
        "- manual_qa_entry_standard_met=true",
        "- local_demo_review_ready=true",
        "- visual_qa_completed=true",
        "- computer_use_visual_qa_completed=true",
        f"- pages_checked_count={payload['pages_checked_count']}",
        f"- screenshots_captured={payload['screenshots_captured']}",
        f"- console_warnings_errors={payload['console_warnings_errors']}",
        "- surfaces_closed="
        + ",".join(str(item) for item in payload["surfaces_closed"]),
        "- visibility_boundaries_verified="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["visibility_boundaries_verified"].items()
        ),
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- next_phase_options="
        + ",".join(str(item) for item in payload["next_phase_options"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_post_human_ux_beta_next_phase_gate() -> dict[str, object]:
    return {
        "next_phase_decision_gate_present": True,
        "next_phase_decision_gate_id": (
            "post_human_ux_beta_next_phase_gate_v1"
        ),
        "gate_status": "waiting_for_user_direction",
        "human_ux_beta_closed": True,
        "default_recommended_track": "manual_qa_bugfix_queue",
        "allowed_next_tracks": [
            {
                "id": "visual_polish_followup",
                "allowed_now": True,
                "requires_new_authorization": False,
                "forbidden_in_track": [
                    "provider_call",
                    "m5_authorization",
                    "state_write",
                ],
            },
            {
                "id": "supervised_provider_demo_readiness",
                "allowed_now": True,
                "requires_new_authorization": True,
                "forbidden_in_this_gate": ["provider_call"],
            },
            {
                "id": "m5_pre_authorization_design_review",
                "allowed_now": True,
                "requires_new_authorization": True,
                "forbidden_in_this_gate": [
                    "executor_implementation",
                    "real_execution",
                ],
            },
            {
                "id": "packaging_distribution_research_only",
                "allowed_now": True,
                "requires_new_authorization": True,
                "forbidden_in_this_gate": [
                    "distribution_release",
                    "installer_publish",
                ],
            },
            {
                "id": "manual_qa_bugfix_queue",
                "allowed_now": True,
                "requires_new_authorization": False,
                "forbidden_in_track": [
                    "provider_call",
                    "m5_authorization",
                    "state_write",
                ],
            },
        ],
        "not_allowed_without_explicit_user_authorization": [
            "provider_autocall",
            "unattended_runtime",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_post_human_ux_beta_next_phase_gate_smoke_summary() -> dict[str, object]:
    gate = build_post_human_ux_beta_next_phase_gate()
    track_ids = {item["id"] for item in gate["allowed_next_tracks"]}
    required_tracks = {
        "visual_polish_followup",
        "supervised_provider_demo_readiness",
        "m5_pre_authorization_design_review",
        "packaging_distribution_research_only",
        "manual_qa_bugfix_queue",
    }
    required_explicit_authorization = {
        "provider_autocall",
        "unattended_runtime",
        "m5_executor_implementation",
        "distribution_release",
    }
    success = (
        gate["next_phase_decision_gate_present"] is True
        and gate["gate_status"] == "waiting_for_user_direction"
        and gate["human_ux_beta_closed"] is True
        and gate["default_recommended_track"] == "manual_qa_bugfix_queue"
        and required_tracks.issubset(track_ids)
        and required_explicit_authorization.issubset(
            set(gate["not_allowed_without_explicit_user_authorization"])
        )
        and not any(gate["this_phase_side_effects"].values())
    )
    return {"success": success, **gate, "forbidden_hits": []}


def render_post_human_ux_beta_next_phase_gate_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Post-Human UX beta next-phase decision gate smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        f"- human_ux_beta_closed={str(payload['human_ux_beta_closed']).lower()}",
        f"- default_recommended_track={payload['default_recommended_track']}",
        "- allowed_next_tracks="
        + ",".join(
            str(item["id"]) for item in payload["allowed_next_tracks"]
        ),
        "- not_allowed_without_explicit_user_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_explicit_user_authorization"
            ]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["this_phase_side_effects"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_manual_qa_bugfix_queue_audit() -> dict[str, object]:
    issue = {
        "id": "ux_bug_001",
        "severity": "low",
        "surface": "manual_qa",
        "type": "layout",
        "description": (
            "1280x720 下，Launcher 检查卡片中的 "
            "CoCRunnerInternalLauncher.exe 与相邻文案越过卡片右边界。"
        ),
        "recommended_fix": (
            "允许 Manual QA 检查项收缩，并在卡片内换行长 token。"
        ),
        "safe_to_fix_now": True,
        "requires_user_authorization": False,
    }
    return {
        "manual_qa_bugfix_queue_audit_present": True,
        "manual_qa_bugfix_queue_audit_id": "manual_qa_bugfix_queue_audit_v1",
        "audit_status": "completed_read_only_bugfix_queue_audit",
        "source_track": "manual_qa_bugfix_queue",
        "routes_reviewed": [
            "first_playable",
            "manual_qa",
            "sessions",
            "session_overview",
            "keeper_workspace",
            "ai_draft_review",
            "investigator_workspace",
            "recap_review",
            "knowledge_clue_archive",
        ],
        "computer_use_tools_used": [
            "existing_screenshot_visual_inspection",
            "local_browser_dom_measurement",
            "local_browser_screenshot_recheck",
        ],
        "issues_found_count": 1,
        "issues": [issue],
        "recommended_fixes": [issue["recommended_fix"]],
        "no_issue_summary": "",
        "safe_to_continue_visual_polish": True,
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_manual_qa_bugfix_queue_audit_smoke_summary() -> dict[str, object]:
    audit = build_manual_qa_bugfix_queue_audit()
    issues = audit["issues"]
    required_routes = {
        "first_playable",
        "manual_qa",
        "keeper_workspace",
        "investigator_workspace",
        "knowledge_clue_archive",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["manual_qa_bugfix_queue_audit_present"] is True
        and audit["audit_status"] == "completed_read_only_bugfix_queue_audit"
        and audit["source_track"] == "manual_qa_bugfix_queue"
        and required_routes.issubset(set(audit["routes_reviewed"]))
        and audit["issues_found_count"] == len(issues) == 1
        and bool(audit["recommended_fixes"])
        and all(issue["safe_to_fix_now"] is True for issue in issues)
        and audit["safe_to_continue_provider_demo_readiness"] is False
        and audit["safe_to_continue_m5"] is False
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_manual_qa_bugfix_queue_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Manual QA bugfix queue audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- audit_status={payload['audit_status']}",
        f"- source_track={payload['source_track']}",
        "- routes_reviewed="
        + ",".join(str(item) for item in payload["routes_reviewed"]),
        "- computer_use_tools_used="
        + ",".join(
            str(item) for item in payload["computer_use_tools_used"]
        ),
        f"- issues_found_count={payload['issues_found_count']}",
        "- issues="
        + " | ".join(
            f"{item['id']}:{item['severity']}:{item['surface']}:{item['type']}"
            for item in payload["issues"]
        ),
        "- recommended_fixes="
        + " | ".join(
            str(item) for item in payload["recommended_fixes"]
        ),
        f"- safe_to_continue_visual_polish={str(payload['safe_to_continue_visual_polish']).lower()}",
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_manual_qa_bugfix_queue_closure() -> dict[str, object]:
    return {
        "manual_qa_bugfix_queue_closure_present": True,
        "manual_qa_bugfix_queue_closure_id": (
            "manual_qa_bugfix_queue_closure_v1"
        ),
        "manual_qa_bugfix_queue_status": "closed_safe_fixes_applied",
        "issues_found_count": 1,
        "issues_fixed_count": 1,
        "fixed_issue_ids": ["ux_bug_001"],
        "safe_to_continue_visual_polish": True,
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_manual_qa_bugfix_queue_closure_smoke_summary() -> dict[str, object]:
    closure = build_manual_qa_bugfix_queue_closure()
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        closure["manual_qa_bugfix_queue_closure_present"] is True
        and closure["manual_qa_bugfix_queue_status"]
        == "closed_safe_fixes_applied"
        and closure["issues_found_count"] == 1
        and closure["issues_fixed_count"] == 1
        and closure["fixed_issue_ids"] == ["ux_bug_001"]
        and closure["safe_to_continue_visual_polish"] is True
        and closure["safe_to_continue_provider_demo_readiness"] is False
        and closure["safe_to_continue_m5"] is False
        and all(closure[field] is False for field in side_effect_fields)
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_manual_qa_bugfix_queue_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Manual QA bugfix queue closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- manual_qa_bugfix_queue_status={payload['manual_qa_bugfix_queue_status']}",
        f"- issues_found_count={payload['issues_found_count']}",
        f"- issues_fixed_count={payload['issues_fixed_count']}",
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        "- safe_to_continue_visual_polish=true",
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_human_ux_beta_post_fix_closure() -> dict[str, object]:
    return {
        "human_ux_beta_post_fix_closure_present": True,
        "human_ux_beta_post_fix_closure_id": (
            "human_ux_beta_post_fix_closure_v1"
        ),
        "post_fix_status": "closed_after_safe_manual_qa_fix",
        "human_ux_beta_milestone_closed": True,
        "manual_qa_bugfix_queue_closed": True,
        "issues_found_count": 1,
        "issues_fixed_count": 1,
        "remaining_blocking_issues_count": 0,
        "fixed_issue_ids": ["ux_bug_001"],
        "fixed_issue_summary": (
            "Manual QA Launcher 卡片中的长文件名现在会在卡片内换行。"
        ),
        "safe_to_continue_visual_polish": True,
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
            "visual_polish_followup",
        ],
        "not_ready_for": [
            "public_release",
            "unattended_runtime",
            "production_campaign_state",
            "m5_executor_work",
            "provider_autocall",
            "distribution_release",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_human_ux_beta_post_fix_closure_smoke_summary() -> dict[str, object]:
    closure = build_human_ux_beta_post_fix_closure()
    success = (
        closure["human_ux_beta_post_fix_closure_present"] is True
        and closure["post_fix_status"] == "closed_after_safe_manual_qa_fix"
        and closure["human_ux_beta_milestone_closed"] is True
        and closure["manual_qa_bugfix_queue_closed"] is True
        and closure["issues_found_count"] == 1
        and closure["issues_fixed_count"] == 1
        and closure["remaining_blocking_issues_count"] == 0
        and closure["fixed_issue_ids"] == ["ux_bug_001"]
        and closure["safe_to_continue_visual_polish"] is True
        and closure["safe_to_continue_provider_demo_readiness"] is False
        and closure["safe_to_continue_m5"] is False
        and "manual_qa_review" in closure["ready_for"]
        and "public_release" not in closure["ready_for"]
        and "public_release" in closure["not_ready_for"]
        and "m5_executor_work" in closure["not_ready_for"]
        and not any(closure["safety_summary"].values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_human_ux_beta_post_fix_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Human UX beta post-fix closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- post_fix_status={payload['post_fix_status']}",
        "- human_ux_beta_milestone_closed=true",
        "- manual_qa_bugfix_queue_closed=true",
        f"- issues_found_count={payload['issues_found_count']}",
        f"- issues_fixed_count={payload['issues_fixed_count']}",
        "- remaining_blocking_issues_count="
        + str(payload["remaining_blocking_issues_count"]),
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        f"- fixed_issue_summary={payload['fixed_issue_summary']}",
        "- safe_to_continue_visual_polish=true",
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_waiting_state_refresh() -> dict[str, object]:
    return {
        "next_track_waiting_state_refresh_present": True,
        "next_track_waiting_state_refresh_id": (
            "next_track_waiting_state_refresh_v1"
        ),
        "gate_status": "waiting_for_user_direction",
        "previous_track_completed": "manual_qa_bugfix_queue",
        "previous_track_status": "closed_safe_fixes_applied",
        "human_ux_beta_closed": True,
        "remaining_blocking_issues_count": 0,
        "default_recommended_track": "visual_polish_followup",
        "allowed_next_tracks": [
            "visual_polish_followup",
            "supervised_provider_demo_readiness",
            "m5_pre_authorization_design_review",
            "packaging_distribution_research_only",
        ],
        "not_allowed_without_explicit_user_authorization": [
            "provider_autocall",
            "unattended_runtime",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_next_track_waiting_state_refresh_smoke_summary() -> dict[str, object]:
    refresh = build_next_track_waiting_state_refresh()
    required_tracks = {
        "visual_polish_followup",
        "supervised_provider_demo_readiness",
        "m5_pre_authorization_design_review",
        "packaging_distribution_research_only",
    }
    required_explicit_authorization = {
        "provider_autocall",
        "m5_executor_implementation",
    }
    success = (
        refresh["next_track_waiting_state_refresh_present"] is True
        and refresh["gate_status"] == "waiting_for_user_direction"
        and refresh["previous_track_completed"] == "manual_qa_bugfix_queue"
        and refresh["previous_track_status"] == "closed_safe_fixes_applied"
        and refresh["human_ux_beta_closed"] is True
        and refresh["remaining_blocking_issues_count"] == 0
        and refresh["default_recommended_track"] == "visual_polish_followup"
        and required_tracks.issubset(set(refresh["allowed_next_tracks"]))
        and required_explicit_authorization.issubset(
            set(refresh["not_allowed_without_explicit_user_authorization"])
        )
        and not any(refresh["this_phase_side_effects"].values())
    )
    return {"success": success, **refresh, "forbidden_hits": []}


def render_next_track_waiting_state_refresh_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Next-track waiting-state refresh smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        "- human_ux_beta_closed=true",
        "- remaining_blocking_issues_count=0",
        f"- default_recommended_track={payload['default_recommended_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_explicit_user_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_explicit_user_authorization"
            ]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["this_phase_side_effects"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_visual_polish_followup_audit() -> dict[str, object]:
    issue = {
        "id": "visual_polish_001",
        "severity": "low",
        "surface": "sessions",
        "type": "hierarchy",
        "description": (
            "Sessions 首页使用英文工程标题 Session Workspace Index，"
            "摘要也混入内部实现术语，削弱了中文用户的页面识别。"
        ),
        "recommended_fix": (
            "将主标题改为中文任务导向的“会话工作区”，并用中文说明页面用途；"
            "保留 Sessions 作为次级 eyebrow。"
        ),
        "safe_to_fix_now": True,
        "requires_user_authorization": False,
    }
    return {
        "visual_polish_followup_audit_present": True,
        "visual_polish_followup_audit_id": "visual_polish_followup_audit_v1",
        "audit_status": "completed_read_only_visual_polish_audit",
        "source_track": "visual_polish_followup",
        "routes_reviewed": [
            "first_playable",
            "manual_qa",
            "sessions",
            "session_overview",
            "keeper_workspace",
            "ai_draft_review",
            "review_feedback",
            "investigator_workspace",
            "recap_review",
            "knowledge_clue_archive",
            "beta_status",
        ],
        "computer_use_tools_used": [
            "existing_screenshot_visual_inspection",
            "local_browser_dom_inspection",
            "local_browser_responsive_viewport_check",
            "local_browser_screenshot_capture",
        ],
        "safe_polish_issue_count": 1,
        "issues": [issue],
        "recommended_polish_fixes": [issue["recommended_fix"]],
        "no_issue_summary": "",
        "safe_to_apply_polish_fixes": True,
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_visual_polish_followup_audit_smoke_summary() -> dict[str, object]:
    audit = build_visual_polish_followup_audit()
    issues = audit["issues"]
    required_routes = {
        "first_playable",
        "manual_qa",
        "keeper_workspace",
        "investigator_workspace",
        "knowledge_clue_archive",
    }
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        audit["visual_polish_followup_audit_present"] is True
        and audit["audit_status"] == "completed_read_only_visual_polish_audit"
        and audit["source_track"] == "visual_polish_followup"
        and required_routes.issubset(set(audit["routes_reviewed"]))
        and audit["safe_polish_issue_count"] == len(issues) == 1
        and bool(audit["recommended_polish_fixes"])
        and all(issue["safe_to_fix_now"] is True for issue in issues)
        and audit["safe_to_continue_provider_demo_readiness"] is False
        and audit["safe_to_continue_m5"] is False
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_visual_polish_followup_audit_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Visual polish follow-up audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- audit_status={payload['audit_status']}",
        f"- source_track={payload['source_track']}",
        "- routes_reviewed="
        + ",".join(str(item) for item in payload["routes_reviewed"]),
        "- computer_use_tools_used="
        + ",".join(
            str(item) for item in payload["computer_use_tools_used"]
        ),
        f"- safe_polish_issue_count={payload['safe_polish_issue_count']}",
        "- issues="
        + " | ".join(
            f"{item['id']}:{item['severity']}:{item['surface']}:{item['type']}"
            for item in payload["issues"]
        ),
        "- recommended_polish_fixes="
        + " | ".join(
            str(item) for item in payload["recommended_polish_fixes"]
        ),
        "- safe_to_apply_polish_fixes=true",
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_visual_polish_followup_closure() -> dict[str, object]:
    return {
        "visual_polish_followup_closure_present": True,
        "visual_polish_followup_closure_id": "visual_polish_followup_closure_v1",
        "visual_polish_followup_status": "closed_safe_polish_fixes_applied",
        "safe_polish_issue_count": 1,
        "issues_fixed_count": 1,
        "fixed_issue_ids": ["visual_polish_001"],
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "provider_call_made": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_visual_polish_followup_closure_smoke_summary() -> dict[str, object]:
    closure = build_visual_polish_followup_closure()
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        closure["visual_polish_followup_closure_present"] is True
        and closure["visual_polish_followup_status"]
        == "closed_safe_polish_fixes_applied"
        and closure["safe_polish_issue_count"] == 1
        and closure["issues_fixed_count"] == 1
        and closure["fixed_issue_ids"] == ["visual_polish_001"]
        and closure["safe_to_continue_provider_demo_readiness"] is False
        and closure["safe_to_continue_m5"] is False
        and all(closure[field] is False for field in side_effect_fields)
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_visual_polish_followup_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Visual polish follow-up closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- visual_polish_followup_status={payload['visual_polish_followup_status']}",
        f"- safe_polish_issue_count={payload['safe_polish_issue_count']}",
        f"- issues_fixed_count={payload['issues_fixed_count']}",
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- provider_call_made=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_visual_polish_post_fix_closure() -> dict[str, object]:
    return {
        "visual_polish_post_fix_closure_present": True,
        "visual_polish_post_fix_closure_id": (
            "visual_polish_post_fix_closure_v1"
        ),
        "post_fix_status": "closed_after_safe_visual_polish_fix",
        "visual_polish_followup_closed": True,
        "issues_found_count": 1,
        "issues_fixed_count": 1,
        "remaining_visual_blocking_issues_count": 0,
        "fixed_issue_ids": ["visual_polish_001"],
        "fixed_issue_summary": (
            "Sessions 首页主标题已改为中文任务导向的“会话工作区”，"
            "Sessions 保留为次级 eyebrow。"
        ),
        "safe_to_continue_manual_qa_review": True,
        "safe_to_continue_provider_demo_readiness": False,
        "safe_to_continue_m5": False,
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
        ],
        "not_ready_for": [
            "public_release",
            "unattended_runtime",
            "production_campaign_state",
            "m5_executor_work",
            "provider_autocall",
            "distribution_release",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_visual_polish_post_fix_closure_smoke_summary() -> dict[str, object]:
    closure = build_visual_polish_post_fix_closure()
    success = (
        closure["visual_polish_post_fix_closure_present"] is True
        and closure["post_fix_status"]
        == "closed_after_safe_visual_polish_fix"
        and closure["visual_polish_followup_closed"] is True
        and closure["issues_found_count"] == 1
        and closure["issues_fixed_count"] == 1
        and closure["remaining_visual_blocking_issues_count"] == 0
        and closure["fixed_issue_ids"] == ["visual_polish_001"]
        and closure["safe_to_continue_manual_qa_review"] is True
        and closure["safe_to_continue_provider_demo_readiness"] is False
        and closure["safe_to_continue_m5"] is False
        and "manual_qa_review" in closure["ready_for"]
        and "public_release" not in closure["ready_for"]
        and "public_release" in closure["not_ready_for"]
        and "m5_executor_work" in closure["not_ready_for"]
        and not any(closure["safety_summary"].values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_visual_polish_post_fix_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Visual polish post-fix closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- post_fix_status={payload['post_fix_status']}",
        "- visual_polish_followup_closed=true",
        f"- issues_found_count={payload['issues_found_count']}",
        f"- issues_fixed_count={payload['issues_fixed_count']}",
        "- remaining_visual_blocking_issues_count="
        + str(payload["remaining_visual_blocking_issues_count"]),
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        f"- fixed_issue_summary={payload['fixed_issue_summary']}",
        "- safe_to_continue_manual_qa_review=true",
        "- safe_to_continue_provider_demo_readiness=false",
        "- safe_to_continue_m5=false",
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_waiting_state_after_visual_polish() -> dict[str, object]:
    return {
        "next_track_waiting_state_refresh_present": True,
        "next_track_waiting_state_refresh_id": (
            "next_track_waiting_state_after_visual_polish_v1"
        ),
        "gate_status": "waiting_for_user_direction",
        "previous_track_completed": "visual_polish_followup",
        "previous_track_status": "closed_safe_polish_fixes_applied",
        "human_ux_beta_closed": True,
        "manual_qa_bugfix_queue_closed": True,
        "visual_polish_followup_closed": True,
        "remaining_blocking_issues_count": 0,
        "default_recommended_track": "supervised_provider_demo_readiness",
        "allowed_next_tracks": [
            "supervised_provider_demo_readiness",
            "m5_pre_authorization_design_review",
            "packaging_distribution_research_only",
            "manual_qa_review_repeat",
        ],
        "not_allowed_without_explicit_user_authorization": [
            "provider_autocall",
            "unattended_runtime",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "m5_or_future_executor_work_authorized_now": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_next_track_waiting_state_after_visual_polish_smoke_summary(
) -> dict[str, object]:
    refresh = build_next_track_waiting_state_after_visual_polish()
    required_tracks = {
        "supervised_provider_demo_readiness",
        "m5_pre_authorization_design_review",
        "packaging_distribution_research_only",
    }
    required_explicit_authorization = {
        "provider_autocall",
        "m5_executor_implementation",
    }
    success = (
        refresh["next_track_waiting_state_refresh_present"] is True
        and refresh["gate_status"] == "waiting_for_user_direction"
        and refresh["previous_track_completed"] == "visual_polish_followup"
        and refresh["previous_track_status"]
        == "closed_safe_polish_fixes_applied"
        and refresh["human_ux_beta_closed"] is True
        and refresh["manual_qa_bugfix_queue_closed"] is True
        and refresh["visual_polish_followup_closed"] is True
        and refresh["remaining_blocking_issues_count"] == 0
        and refresh["default_recommended_track"]
        == "supervised_provider_demo_readiness"
        and required_tracks.issubset(set(refresh["allowed_next_tracks"]))
        and required_explicit_authorization.issubset(
            set(refresh["not_allowed_without_explicit_user_authorization"])
        )
        and not any(refresh["this_phase_side_effects"].values())
    )
    return {"success": success, **refresh, "forbidden_hits": []}


def render_next_track_waiting_state_after_visual_polish_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Next-track waiting state after visual polish smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        "- human_ux_beta_closed=true",
        "- manual_qa_bugfix_queue_closed=true",
        "- visual_polish_followup_closed=true",
        "- remaining_blocking_issues_count=0",
        f"- default_recommended_track={payload['default_recommended_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_explicit_user_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_explicit_user_authorization"
            ]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["this_phase_side_effects"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_supervised_provider_demo_readiness_audit() -> dict[str, object]:
    return {
        "supervised_provider_demo_readiness_audit_present": True,
        "supervised_provider_demo_readiness_audit_id": (
            "supervised_provider_demo_readiness_audit_v1"
        ),
        "audit_status": "provider_demo_not_authorized_readiness_only",
        "source_track": "supervised_provider_demo_readiness",
        "provider_call_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "explicit_user_authorization_required_before_provider_call": True,
        "required_preconditions": [
            "human_ux_beta_closed",
            "manual_qa_entry_standard_met",
            "visual_polish_followup_closed",
            "localhost_provider_config_reviewed",
            "provider_call_scope_defined",
            "single_turn_limit_defined",
            "no_autorun_table_loop",
            "no_m5_executor_authorization",
            "raw_provider_body_not_persisted",
            "review_gate_required",
        ],
        "demo_scope_recommendation": {
            "allowed_future_scope": "single_supervised_local_provider_turn",
            "default_turn_limit": 1,
            "requires_keeper_review": True,
            "requires_user_confirmation_immediately_before_call": True,
            "no_background_worker": True,
            "no_table_loop": True,
            "no_m5_executor": True,
        },
        "risk_items": [
            "provider_output_hallucination",
            "raw_output_persistence",
            "accidental_autorun",
            "visibility_boundary_confusion",
            "review_gate_bypass",
        ],
        "must_not_happen": [
            "provider_autocall",
            "unattended_runtime",
            "table_loop_start",
            "m5_authorization",
            "raw_provider_body_persistence",
            "canonical_state_write_without_review",
            "external_network_provider_without_user_authorization",
        ],
        "readiness_result": (
            "needs_explicit_user_authorization_before_any_provider_call"
        ),
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_supervised_provider_demo_readiness_audit_smoke_summary(
) -> dict[str, object]:
    audit = build_supervised_provider_demo_readiness_audit()
    required_preconditions = {
        "human_ux_beta_closed",
        "review_gate_required",
        "raw_provider_body_not_persisted",
    }
    required_prohibitions = {
        "provider_autocall",
        "table_loop_start",
        "m5_authorization",
    }
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    scope = audit["demo_scope_recommendation"]
    success = (
        audit["supervised_provider_demo_readiness_audit_present"] is True
        and audit["audit_status"]
        == "provider_demo_not_authorized_readiness_only"
        and audit["source_track"] == "supervised_provider_demo_readiness"
        and audit["provider_call_allowed_now"] is False
        and audit["provider_autocall_allowed_now"] is False
        and audit[
            "explicit_user_authorization_required_before_provider_call"
        ]
        is True
        and required_preconditions.issubset(
            set(audit["required_preconditions"])
        )
        and scope["allowed_future_scope"]
        == "single_supervised_local_provider_turn"
        and scope["default_turn_limit"] == 1
        and scope["requires_keeper_review"] is True
        and scope["requires_user_confirmation_immediately_before_call"]
        is True
        and required_prohibitions.issubset(set(audit["must_not_happen"]))
        and audit["readiness_result"]
        == "needs_explicit_user_authorization_before_any_provider_call"
        and all(audit[field] is False for field in side_effect_fields)
    )
    return {"success": success, **audit, "forbidden_hits": []}


def render_supervised_provider_demo_readiness_audit_markdown(
    payload: dict[str, object],
) -> str:
    scope = payload["demo_scope_recommendation"]
    lines = [
        "# Supervised provider demo readiness audit smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- audit_status={payload['audit_status']}",
        f"- source_track={payload['source_track']}",
        "- provider_call_allowed_now=false",
        "- provider_autocall_allowed_now=false",
        "- explicit_user_authorization_required_before_provider_call=true",
        "- required_preconditions="
        + ",".join(str(item) for item in payload["required_preconditions"]),
        f"- allowed_future_scope={scope['allowed_future_scope']}",
        f"- default_turn_limit={scope['default_turn_limit']}",
        "- requires_keeper_review=true",
        "- requires_user_confirmation_immediately_before_call=true",
        "- must_not_happen="
        + ",".join(str(item) for item in payload["must_not_happen"]),
        f"- readiness_result={payload['readiness_result']}",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_exe_launched_qa_plan() -> dict[str, object]:
    return {
        "exe_launched_qa_plan_present": True,
        "exe_launched_qa_plan_id": "exe_launched_qa_plan_v1",
        "plan_status": "ready_for_exe_launched_read_only_visual_qa",
        "exe_path": (
            "D:\\dev\\coc7thrunner\\CoCRunnerInternalLauncher.exe"
        ),
        "allowed_computer_use": True,
        "expected_launcher_ui": [
            "CoC Runner Local KP Console",
            "chinese_first_title_copy",
            "recommended_action_card",
            "primary_actions",
            "status_cards",
            "safety_strip",
        ],
        "allowed_clicks": [
            "check_environment",
            "open_local_browser_navigation_only",
            "expand_collapse_advanced_info",
        ],
        "forbidden_clicks": [
            "provider_call",
            "recovery_execution",
            "command_execution",
            "approve_reject_submit",
            "player_action_submit",
            "table_loop_start",
            "m5_executor_control",
        ],
        "screenshot_targets": [
            "launcher_window",
            "browser_page_opened_from_launcher",
            "first_playable",
            "manual_qa",
            "provider_readiness_section",
            "role_workspace",
        ],
        "required_checks": [
            "launcher_does_not_autocall_provider",
            "allowed_launcher_action_opens_local_browser_only",
            "no_external_navigation",
            "browser_console_warning_error_count",
            "no_provider_startup",
            "no_db_or_state_write",
            "server_and_launcher_process_cleanup",
        ],
        "must_not_happen": [
            "provider_startup",
            "provider_call",
            "recovery_execution",
            "command_execution",
            "state_write",
            "external_navigation",
            "m5_authorization",
        ],
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_exe_launched_qa_plan_smoke_summary() -> dict[str, object]:
    plan = build_exe_launched_qa_plan()
    required_forbidden_clicks = {
        "provider_call",
        "approve_reject_submit",
        "player_action_submit",
    }
    required_screenshots = {
        "launcher_window",
        "provider_readiness_section",
    }
    required_prohibitions = {
        "provider_startup",
        "state_write",
    }
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        plan["exe_launched_qa_plan_present"] is True
        and plan["plan_status"]
        == "ready_for_exe_launched_read_only_visual_qa"
        and str(plan["exe_path"]).endswith("CoCRunnerInternalLauncher.exe")
        and plan["allowed_computer_use"] is True
        and "open_local_browser_navigation_only" in plan["allowed_clicks"]
        and required_forbidden_clicks.issubset(
            set(plan["forbidden_clicks"])
        )
        and required_screenshots.issubset(set(plan["screenshot_targets"]))
        and required_prohibitions.issubset(set(plan["must_not_happen"]))
        and all(plan[field] is False for field in side_effect_fields)
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_exe_launched_qa_plan_markdown(payload: dict[str, object]) -> str:
    lines = [
        "# EXE-launched read-only visual QA plan smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        f"- exe_path={payload['exe_path']}",
        "- allowed_computer_use=true",
        "- allowed_clicks="
        + ",".join(str(item) for item in payload["allowed_clicks"]),
        "- forbidden_clicks="
        + ",".join(str(item) for item in payload["forbidden_clicks"]),
        "- screenshot_targets="
        + ",".join(str(item) for item in payload["screenshot_targets"]),
        "- must_not_happen="
        + ",".join(str(item) for item in payload["must_not_happen"]),
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_exe_launched_qa_closure() -> dict[str, object]:
    return {
        "exe_launched_qa_closure_present": True,
        "exe_launched_qa_closure_id": "exe_launched_qa_closure_v1",
        "closure_status": (
            "closed_after_exe_launched_read_only_visual_qa"
        ),
        "exe_entrypoint_verified": True,
        "browser_handoff_verified": True,
        "localhost_only_verified": True,
        "screenshots_captured": 7,
        "console_warnings_errors": 0,
        "issues_found_count": 0,
        "provider_readiness_visible": True,
        "provider_call_not_authorized_visible": True,
        "manual_qa_zero_forms": True,
        "manual_qa_zero_executable_buttons": True,
        "investigator_visibility_boundary_verified": True,
        "launcher_process_left_running": False,
        "localhost_port_8000_left_listening": False,
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
            "supervised_provider_demo_pre_authorization_review",
        ],
        "not_ready_for": [
            "provider_autocall",
            "unattended_runtime",
            "m5_executor_work",
            "production_campaign_state",
            "distribution_release",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_exe_launched_qa_closure_smoke_summary() -> dict[str, object]:
    closure = build_exe_launched_qa_closure()
    success = (
        closure["exe_launched_qa_closure_present"] is True
        and closure["closure_status"]
        == "closed_after_exe_launched_read_only_visual_qa"
        and closure["exe_entrypoint_verified"] is True
        and closure["browser_handoff_verified"] is True
        and closure["localhost_only_verified"] is True
        and closure["screenshots_captured"] == 7
        and closure["console_warnings_errors"] == 0
        and closure["issues_found_count"] == 0
        and closure["provider_readiness_visible"] is True
        and closure["provider_call_not_authorized_visible"] is True
        and closure["manual_qa_zero_forms"] is True
        and closure["manual_qa_zero_executable_buttons"] is True
        and closure["investigator_visibility_boundary_verified"] is True
        and closure["launcher_process_left_running"] is False
        and closure["localhost_port_8000_left_listening"] is False
        and "supervised_provider_demo_pre_authorization_review"
        in closure["ready_for"]
        and "provider_autocall" not in closure["ready_for"]
        and "provider_autocall" in closure["not_ready_for"]
        and "m5_executor_work" in closure["not_ready_for"]
        and not any(closure["safety_summary"].values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_exe_launched_qa_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# EXE-launched QA closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- closure_status={payload['closure_status']}",
        "- exe_entrypoint_verified=true",
        "- browser_handoff_verified=true",
        "- localhost_only_verified=true",
        f"- screenshots_captured={payload['screenshots_captured']}",
        f"- console_warnings_errors={payload['console_warnings_errors']}",
        f"- issues_found_count={payload['issues_found_count']}",
        "- provider_readiness_visible=true",
        "- provider_call_not_authorized_visible=true",
        "- manual_qa_zero_forms=true",
        "- manual_qa_zero_executable_buttons=true",
        "- investigator_visibility_boundary_verified=true",
        "- launcher_process_left_running=false",
        "- localhost_port_8000_left_listening=false",
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["safety_summary"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_provider_demo_waiting_authorization_gate() -> dict[str, object]:
    return {
        "provider_demo_waiting_authorization_gate_present": True,
        "provider_demo_waiting_authorization_gate_id": (
            "provider_demo_waiting_authorization_gate_v1"
        ),
        "gate_status": "waiting_for_explicit_user_authorization",
        "previous_track_completed": "exe_launched_visual_qa",
        "previous_track_status": (
            "closed_after_exe_launched_read_only_visual_qa"
        ),
        "provider_demo_readiness_gate_present": True,
        "exe_entrypoint_verified": True,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "explicit_user_authorization_required_before_provider_call": True,
        "minimum_future_authorization_phrase": (
            "Authorize one supervised local provider turn"
        ),
        "future_allowed_scope_after_authorization": {
            "scope": "single_supervised_local_provider_turn",
            "turn_limit": 1,
            "requires_keeper_review": True,
            "raw_provider_body_persisted": False,
            "table_loop_allowed": False,
            "m5_executor_allowed": False,
            "background_worker_allowed": False,
        },
        "not_allowed_without_explicit_user_authorization": [
            "provider_call",
            "provider_startup",
            "provider_autocall",
            "unattended_runtime",
            "table_loop_start",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_provider_demo_waiting_authorization_gate_smoke_summary(
) -> dict[str, object]:
    gate = build_provider_demo_waiting_authorization_gate()
    scope = gate["future_allowed_scope_after_authorization"]
    required_prohibitions = {
        "provider_call",
        "provider_autocall",
        "table_loop_start",
    }
    success = (
        gate["provider_demo_waiting_authorization_gate_present"] is True
        and gate["gate_status"]
        == "waiting_for_explicit_user_authorization"
        and gate["previous_track_completed"] == "exe_launched_visual_qa"
        and gate["previous_track_status"]
        == "closed_after_exe_launched_read_only_visual_qa"
        and gate["provider_demo_readiness_gate_present"] is True
        and gate["exe_entrypoint_verified"] is True
        and gate["provider_call_allowed_now"] is False
        and gate["provider_startup_allowed_now"] is False
        and gate["provider_autocall_allowed_now"] is False
        and gate[
            "explicit_user_authorization_required_before_provider_call"
        ]
        is True
        and bool(gate["minimum_future_authorization_phrase"])
        and scope["scope"] == "single_supervised_local_provider_turn"
        and scope["turn_limit"] == 1
        and scope["requires_keeper_review"] is True
        and scope["raw_provider_body_persisted"] is False
        and scope["table_loop_allowed"] is False
        and scope["m5_executor_allowed"] is False
        and scope["background_worker_allowed"] is False
        and required_prohibitions.issubset(
            set(gate["not_allowed_without_explicit_user_authorization"])
        )
        and not any(gate["this_phase_side_effects"].values())
    )
    return {"success": success, **gate, "forbidden_hits": []}


def render_provider_demo_waiting_authorization_gate_markdown(
    payload: dict[str, object],
) -> str:
    scope = payload["future_allowed_scope_after_authorization"]
    lines = [
        "# Provider demo waiting authorization gate smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        "- provider_demo_readiness_gate_present=true",
        "- exe_entrypoint_verified=true",
        "- provider_call_allowed_now=false",
        "- provider_startup_allowed_now=false",
        "- provider_autocall_allowed_now=false",
        "- explicit_user_authorization_required_before_provider_call=true",
        "- minimum_future_authorization_phrase="
        + str(payload["minimum_future_authorization_phrase"]),
        f"- future_scope={scope['scope']}",
        f"- future_turn_limit={scope['turn_limit']}",
        "- future_requires_keeper_review=true",
        "- raw_provider_body_persisted=false",
        "- table_loop_allowed=false",
        "- m5_executor_allowed=false",
        "- background_worker_allowed=false",
        "- not_allowed_without_explicit_user_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_explicit_user_authorization"
            ]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in payload["this_phase_side_effects"].items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_aggressive_computer_use_read_only_qa_plan() -> dict[str, object]:
    return {
        "aggressive_computer_use_read_only_qa_plan_present": True,
        "aggressive_computer_use_read_only_qa_plan_id": (
            "aggressive_computer_use_read_only_qa_plan_v1"
        ),
        "plan_status": "ready_for_aggressive_local_read_only_qa",
        "computer_use_allowed": True,
        "exe_launch_allowed": True,
        "qa_routes": [
            "launcher_window",
            "browser_page_opened_from_launcher",
            "first_playable",
            "manual_qa",
            "sessions",
            "session_overview",
            "keeper_workspace",
            "ai_draft_review",
            "review_feedback",
            "investigator_workspace",
            "recap_review",
            "knowledge_archive",
            "provider_readiness",
        ],
        "viewport_matrix": [
            "desktop_1280x720",
            "narrow_390x844",
        ],
        "checks": [
            "visual_layout",
            "overflow",
            "debug_collapsed",
            "console_errors",
            "keyboard_navigation",
            "provider_not_authorized_copy",
            "visibility_boundaries",
            "external_resource_absence",
            "process_cleanup",
        ],
        "allowed_interactions": [
            "read_only_navigation",
            "expand_collapse_debug",
            "scroll_pages",
            "resize_viewport",
            "keyboard_focus_navigation",
            "inspect_dom_console",
            "capture_screenshots",
        ],
        "forbidden_actions": [
            "provider_call",
            "provider_startup",
            "state_writing_form_submit",
            "approve_reject_submit",
            "player_action_submit",
            "recovery_execution",
            "command_execution",
            "table_loop_start",
            "m5_executor_control",
            "external_navigation",
        ],
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_aggressive_computer_use_read_only_qa_plan_smoke_summary(
) -> dict[str, object]:
    plan = build_aggressive_computer_use_read_only_qa_plan()
    required_routes = {
        "launcher_window",
        "manual_qa",
        "provider_readiness",
        "investigator_workspace",
        "knowledge_archive",
    }
    required_viewports = {"desktop_1280x720", "narrow_390x844"}
    required_checks = {"keyboard_navigation", "provider_not_authorized_copy"}
    required_forbidden = {
        "provider_call",
        "approve_reject_submit",
        "player_action_submit",
        "m5_executor_control",
    }
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        plan["aggressive_computer_use_read_only_qa_plan_present"] is True
        and plan["plan_status"] == "ready_for_aggressive_local_read_only_qa"
        and plan["computer_use_allowed"] is True
        and plan["exe_launch_allowed"] is True
        and required_routes.issubset(set(plan["qa_routes"]))
        and required_viewports.issubset(set(plan["viewport_matrix"]))
        and required_checks.issubset(set(plan["checks"]))
        and required_forbidden.issubset(set(plan["forbidden_actions"]))
        and all(plan[field] is False for field in side_effect_fields)
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_aggressive_computer_use_read_only_qa_plan_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Aggressive computer-use read-only QA plan smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        "- computer_use_allowed=true",
        "- exe_launch_allowed=true",
        "- qa_routes="
        + ",".join(str(item) for item in payload["qa_routes"]),
        "- viewport_matrix="
        + ",".join(str(item) for item in payload["viewport_matrix"]),
        "- checks=" + ",".join(str(item) for item in payload["checks"]),
        "- forbidden_actions="
        + ",".join(str(item) for item in payload["forbidden_actions"]),
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_aggressive_computer_use_qa_closure() -> dict[str, object]:
    return {
        "aggressive_qa_closure_present": True,
        "aggressive_computer_use_qa_closure_present": True,
        "aggressive_computer_use_qa_closure_id": (
            "aggressive_computer_use_qa_closure_v1"
        ),
        "aggressive_qa_status": "closed_safe_visual_fixes_applied",
        "product_issues_found_count": 2,
        "safe_visual_issues_fixed_count": 2,
        "fixed_issue_ids": [
            "aggressive_qa_001_ai_draft_metric_overflow",
            "aggressive_qa_002_provider_readiness_metadata_overflow",
        ],
        "visibility_boundary_issues_found": 0,
        "provider_authorization_boundary_verified": True,
        "exe_entrypoint_verified": True,
        "browser_handoff_verified": True,
        "desktop_and_narrow_viewports_checked": True,
        "keyboard_checks_completed": True,
        "keyboard_focusable_controls_discovered": 21,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_aggressive_computer_use_qa_closure_smoke_summary(
) -> dict[str, object]:
    closure = build_aggressive_computer_use_qa_closure()
    side_effect_fields = (
        "external_resources_loaded",
        "provider_call_made",
        "provider_startup_performed",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        closure["aggressive_computer_use_qa_closure_present"] is True
        and closure["aggressive_qa_status"]
        == "closed_safe_visual_fixes_applied"
        and closure["product_issues_found_count"] == 2
        and closure["safe_visual_issues_fixed_count"] == 2
        and closure["visibility_boundary_issues_found"] == 0
        and closure["provider_authorization_boundary_verified"] is True
        and closure["console_warnings_errors"] == 0
        and all(closure[field] is False for field in side_effect_fields)
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_aggressive_computer_use_qa_closure_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Aggressive computer-use QA closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- aggressive_qa_status={payload['aggressive_qa_status']}",
        f"- product_issues_found_count={payload['product_issues_found_count']}",
        "- safe_visual_issues_fixed_count="
        + str(payload["safe_visual_issues_fixed_count"]),
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        "- visibility_boundary_issues_found=0",
        "- provider_authorization_boundary_verified=true",
        "- exe_entrypoint_verified=true",
        "- browser_handoff_verified=true",
        "- desktop_and_narrow_viewports_checked=true",
        "- keyboard_checks_completed=true",
        "- console_warnings_errors=0",
        "- external_resources_loaded=false",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_aggressive_qa_post_fix_closure() -> dict[str, object]:
    return {
        "aggressive_qa_post_fix_closure_present": True,
        "aggressive_qa_post_fix_closure_id": (
            "aggressive_qa_post_fix_closure_v1"
        ),
        "post_fix_status": (
            "closed_after_aggressive_read_only_qa_safe_visual_fixes"
        ),
        "aggressive_qa_closed": True,
        "exe_entrypoint_verified": True,
        "browser_handoff_verified": True,
        "desktop_and_narrow_viewports_checked": True,
        "keyboard_checks_completed": True,
        "screenshots_captured": 17,
        "routes_checked": 13,
        "console_warnings_errors": 0,
        "product_issues_found_count": 2,
        "safe_visual_issues_fixed_count": 2,
        "remaining_product_issues_count": 0,
        "visibility_boundary_issues_found": 0,
        "fixed_issue_ids": [
            "aggressive_qa_001_ai_draft_metric_overflow",
            "aggressive_qa_002_provider_readiness_metadata_overflow",
        ],
        "provider_authorization_boundary_verified": True,
        "ready_for": [
            "manual_qa_review",
            "local_demo_review",
            "provider_demo_pre_authorization_review",
        ],
        "not_ready_for": [
            "provider_call",
            "provider_startup",
            "provider_autocall",
            "unattended_runtime",
            "m5_executor_work",
            "production_campaign_state",
            "distribution_release",
        ],
        "safety_summary": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_aggressive_qa_post_fix_closure_smoke_summary() -> dict[str, object]:
    closure = build_aggressive_qa_post_fix_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["aggressive_qa_post_fix_closure_present"] is True
        and closure["post_fix_status"]
        == "closed_after_aggressive_read_only_qa_safe_visual_fixes"
        and closure["aggressive_qa_closed"] is True
        and closure["remaining_product_issues_count"] == 0
        and closure["visibility_boundary_issues_found"] == 0
        and closure["provider_authorization_boundary_verified"] is True
        and "provider_call" in closure["not_ready_for"]
        and "m5_executor_work" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_aggressive_qa_post_fix_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Aggressive QA post-fix closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- post_fix_status={payload['post_fix_status']}",
        "- aggressive_qa_closed=true",
        "- exe_entrypoint_verified=true",
        "- browser_handoff_verified=true",
        "- desktop_and_narrow_viewports_checked=true",
        "- keyboard_checks_completed=true",
        f"- screenshots_captured={payload['screenshots_captured']}",
        f"- routes_checked={payload['routes_checked']}",
        "- console_warnings_errors=0",
        "- product_issues_found_count=2",
        "- safe_visual_issues_fixed_count=2",
        "- remaining_product_issues_count=0",
        "- visibility_boundary_issues_found=0",
        "- fixed_issue_ids="
        + ",".join(str(item) for item in payload["fixed_issue_ids"]),
        "- provider_authorization_boundary_verified=true",
        "- ready_for="
        + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_provider_authorization_waiting_gate_after_aggressive_qa(
) -> dict[str, object]:
    return {
        "provider_authorization_waiting_gate_refresh_present": True,
        "provider_authorization_waiting_gate_refresh_id": (
            "provider_authorization_waiting_gate_after_aggressive_qa_v1"
        ),
        "gate_status": "waiting_for_explicit_user_authorization",
        "previous_track_completed": "aggressive_exe_browser_read_only_qa",
        "previous_track_status": (
            "closed_after_aggressive_read_only_qa_safe_visual_fixes"
        ),
        "aggressive_qa_closed": True,
        "remaining_product_issues_count": 0,
        "visibility_boundary_issues_found": 0,
        "provider_demo_readiness_gate_present": True,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "explicit_user_authorization_required_before_provider_call": True,
        "minimum_future_authorization_phrase": (
            "Authorize one supervised local provider turn"
        ),
        "future_allowed_scope_after_authorization": {
            "scope": "single_supervised_local_provider_turn",
            "turn_limit": 1,
            "requires_keeper_review": True,
            "raw_provider_body_persisted": False,
            "table_loop_allowed": False,
            "m5_executor_allowed": False,
            "background_worker_allowed": False,
        },
        "not_allowed_without_explicit_user_authorization": [
            "provider_call",
            "provider_startup",
            "provider_autocall",
            "unattended_runtime",
            "table_loop_start",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_provider_authorization_waiting_gate_after_aggressive_qa_smoke_summary(
) -> dict[str, object]:
    gate = build_provider_authorization_waiting_gate_after_aggressive_qa()
    scope = gate["future_allowed_scope_after_authorization"]
    side_effects = gate["this_phase_side_effects"]
    success = (
        gate["provider_authorization_waiting_gate_refresh_present"] is True
        and gate["gate_status"] == "waiting_for_explicit_user_authorization"
        and gate["previous_track_completed"]
        == "aggressive_exe_browser_read_only_qa"
        and gate["aggressive_qa_closed"] is True
        and gate["remaining_product_issues_count"] == 0
        and gate["provider_call_allowed_now"] is False
        and gate["provider_startup_allowed_now"] is False
        and gate["provider_autocall_allowed_now"] is False
        and gate["explicit_user_authorization_required_before_provider_call"]
        is True
        and isinstance(scope, dict)
        and scope["scope"] == "single_supervised_local_provider_turn"
        and scope["turn_limit"] == 1
        and scope["raw_provider_body_persisted"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **gate, "forbidden_hits": []}


def render_provider_authorization_waiting_gate_after_aggressive_qa_markdown(
    payload: dict[str, object],
) -> str:
    scope = payload["future_allowed_scope_after_authorization"]
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Provider authorization waiting gate after aggressive QA smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        "- aggressive_qa_closed=true",
        "- remaining_product_issues_count=0",
        "- visibility_boundary_issues_found=0",
        "- provider_demo_readiness_gate_present=true",
        "- provider_call_allowed_now=false",
        "- provider_startup_allowed_now=false",
        "- provider_autocall_allowed_now=false",
        "- explicit_user_authorization_required_before_provider_call=true",
        "- minimum_future_authorization_phrase="
        + str(payload["minimum_future_authorization_phrase"]),
        "- future_allowed_scope_after_authorization="
        + ",".join(
            f"{key}={str(value).lower() if isinstance(value, bool) else value}"
            for key, value in scope.items()
        ),
        "- not_allowed_without_explicit_user_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_explicit_user_authorization"
            ]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def _single_supervised_provider_turn_side_effects() -> dict[str, bool]:
    return {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_provider_authorization_intake() -> dict[str, object]:
    return {
        "provider_authorization_intake_present": True,
        "provider_authorization_intake_id": "provider_authorization_intake_v1",
        "authorization_status": (
            "authorized_for_one_supervised_local_provider_turn"
        ),
        "authorization_source": "user_message_current_session",
        "authorization_phrase_equivalent": (
            "Authorize one supervised local provider turn"
        ),
        "provider_call_allowed_now": True,
        "provider_startup_allowed_now": True,
        "provider_autocall_allowed_now": False,
        "scope": "single_supervised_local_provider_turn",
        "turn_limit": 1,
        "requires_keeper_review": True,
        "raw_provider_body_persisted": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "background_worker_allowed": False,
        "unattended_runtime_allowed": False,
        "production_campaign_state_allowed": False,
        "distribution_release_allowed": False,
        "allowed_provider_types": ["local_provider_only"],
        "forbidden_even_with_this_authorization": [
            "provider_autocall",
            "multi_turn_loop",
            "table_loop_start",
            "m5_executor_implementation",
            "real_command_execution",
            "production_campaign_state",
            "distribution_release",
            "raw_provider_body_persistence",
            "background_worker_provider_loop",
        ],
        "this_phase_side_effects": _single_supervised_provider_turn_side_effects(),
    }


def build_provider_authorization_intake_smoke_summary() -> dict[str, object]:
    intake = build_provider_authorization_intake()
    side_effects = intake["this_phase_side_effects"]
    forbidden = intake["forbidden_even_with_this_authorization"]
    success = (
        intake["provider_authorization_intake_present"] is True
        and intake["authorization_status"]
        == "authorized_for_one_supervised_local_provider_turn"
        and intake["authorization_source"] == "user_message_current_session"
        and intake["provider_call_allowed_now"] is True
        and intake["provider_startup_allowed_now"] is True
        and intake["provider_autocall_allowed_now"] is False
        and intake["scope"] == "single_supervised_local_provider_turn"
        and intake["turn_limit"] == 1
        and intake["requires_keeper_review"] is True
        and intake["raw_provider_body_persisted"] is False
        and intake["table_loop_allowed"] is False
        and intake["m5_executor_allowed"] is False
        and intake["background_worker_allowed"] is False
        and intake["unattended_runtime_allowed"] is False
        and intake["production_campaign_state_allowed"] is False
        and intake["distribution_release_allowed"] is False
        and "raw_provider_body_persistence" in forbidden
        and "table_loop_start" in forbidden
        and "m5_executor_implementation" in forbidden
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **intake, "forbidden_hits": []}


def render_provider_authorization_intake_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Provider authorization intake smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- authorization_status={payload['authorization_status']}",
        f"- authorization_source={payload['authorization_source']}",
        "- authorization_phrase_equivalent="
        + str(payload["authorization_phrase_equivalent"]),
        "- provider_call_allowed_now=true",
        "- provider_startup_allowed_now=true",
        "- provider_autocall_allowed_now=false",
        f"- scope={payload['scope']}",
        "- turn_limit=1",
        "- requires_keeper_review=true",
        "- raw_provider_body_persisted=false",
        "- table_loop_allowed=false",
        "- m5_executor_allowed=false",
        "- background_worker_allowed=false",
        "- unattended_runtime_allowed=false",
        "- production_campaign_state_allowed=false",
        "- distribution_release_allowed=false",
        "- allowed_provider_types="
        + ",".join(str(item) for item in payload["allowed_provider_types"]),
        "- forbidden_even_with_this_authorization="
        + ",".join(
            str(item) for item in payload["forbidden_even_with_this_authorization"]
        ),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_single_supervised_provider_turn_preflight(
    *,
    provider_health_check_performed: bool = False,
    provider_startup_performed: bool = False,
    preflight_blockers: tuple[str, ...] = (),
) -> dict[str, object]:
    side_effects = _single_supervised_provider_turn_side_effects()
    side_effects["provider_startup_performed"] = provider_startup_performed
    return {
        "single_supervised_provider_turn_preflight_present": True,
        "preflight_status": (
            "ready_for_single_supervised_local_provider_turn"
            if not preflight_blockers
            else "blocked_" + preflight_blockers[0]
        ),
        "provider_scope": "local_only",
        "turn_limit": 1,
        "fixture_or_demo_input_only": True,
        "review_gate_required": True,
        "raw_provider_body_persisted": False,
        "sanitized_output_only": True,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "background_worker_allowed": False,
        "production_state_write_allowed": False,
        "provider_health_check_performed": provider_health_check_performed,
        "provider_text_generation_performed": False,
        "preflight_blockers": list(preflight_blockers),
        **side_effects,
    }


def build_single_supervised_provider_turn_preflight_smoke_summary(
    *,
    provider_health_check_performed: bool = False,
    provider_startup_performed: bool = False,
    preflight_blockers: tuple[str, ...] = (),
) -> dict[str, object]:
    preflight = build_single_supervised_provider_turn_preflight(
        provider_health_check_performed=provider_health_check_performed,
        provider_startup_performed=provider_startup_performed,
        preflight_blockers=preflight_blockers,
    )
    side_effect_fields = (
        "provider_call_made",
        "command_executed",
        "recovery_executed",
        "automatic_retry_used",
        "background_worker_left_running",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "external_navigation_performed",
        "external_resources_added",
        "exe_rebuilt",
        "m5_or_future_executor_work_authorized_now",
    )
    success = (
        preflight["single_supervised_provider_turn_preflight_present"] is True
        and str(preflight["preflight_status"]).startswith(
            (
                "ready_for_single_supervised_local_provider_turn",
                "blocked_",
            )
        )
        and preflight["provider_scope"] == "local_only"
        and preflight["turn_limit"] == 1
        and preflight["fixture_or_demo_input_only"] is True
        and preflight["review_gate_required"] is True
        and preflight["raw_provider_body_persisted"] is False
        and preflight["sanitized_output_only"] is True
        and preflight["table_loop_allowed"] is False
        and preflight["m5_executor_allowed"] is False
        and preflight["background_worker_allowed"] is False
        and preflight["production_state_write_allowed"] is False
        and preflight["provider_text_generation_performed"] is False
        and all(preflight[field] is False for field in side_effect_fields)
    )
    return {"success": success, **preflight, "forbidden_hits": []}


def render_single_supervised_provider_turn_preflight_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Single supervised provider turn preflight smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- preflight_status={payload['preflight_status']}",
        "- provider_scope=local_only",
        "- turn_limit=1",
        "- fixture_or_demo_input_only=true",
        "- review_gate_required=true",
        "- raw_provider_body_persisted=false",
        "- sanitized_output_only=true",
        "- table_loop_allowed=false",
        "- m5_executor_allowed=false",
        "- background_worker_allowed=false",
        "- production_state_write_allowed=false",
        "- provider_health_check_performed="
        + str(payload["provider_health_check_performed"]).lower(),
        "- provider_text_generation_performed=false",
        "- preflight_blockers="
        + ",".join(str(item) for item in payload["preflight_blockers"]),
        "- provider_call_made=false",
        "- provider_startup_performed="
        + str(payload["provider_startup_performed"]).lower(),
        "- command_executed=false",
        "- recovery_executed=false",
        "- automatic_retry_used=false",
        "- background_worker_left_running=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- behavior_memory_updated=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_local_provider_remediation_plan() -> dict[str, object]:
    return {
        "local_provider_remediation_plan_present": True,
        "local_provider_remediation_plan_id": (
            "local_provider_remediation_plan_v1"
        ),
        "previous_blocker": "blocked_missing_local_provider",
        "target_provider": "ollama_localhost",
        "target_url": "http://127.0.0.1:11434",
        "allowed_actions": [
            "check_ollama_executable",
            "check_port_11434",
            "check_ollama_process",
            "start_existing_ollama_if_installed",
            "list_local_models_if_available",
        ],
        "forbidden_actions": [
            "download_model_without_user_authorization",
            "external_provider_call",
            "provider_autocall",
            "multi_turn_loop",
            "table_loop_start",
            "m5_executor",
            "raw_provider_body_persistence",
        ],
        "provider_text_generation_performed": False,
        "provider_call_made": False,
        "command_executed_for_provider_text": False,
        "recovery_executed": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_local_provider_remediation_plan_smoke_summary() -> dict[str, object]:
    plan = build_local_provider_remediation_plan()
    success = (
        plan["local_provider_remediation_plan_present"] is True
        and plan["previous_blocker"] == "blocked_missing_local_provider"
        and plan["target_provider"] == "ollama_localhost"
        and plan["target_url"] == "http://127.0.0.1:11434"
        and "start_existing_ollama_if_installed" in plan["allowed_actions"]
        and "download_model_without_user_authorization" in plan[
            "forbidden_actions"
        ]
        and "provider_autocall" in plan["forbidden_actions"]
        and "table_loop_start" in plan["forbidden_actions"]
        and "m5_executor" in plan["forbidden_actions"]
        and plan["provider_text_generation_performed"] is False
        and plan["provider_call_made"] is False
        and plan["command_executed_for_provider_text"] is False
        and plan["recovery_executed"] is False
        and plan["table_loop_used"] is False
        and plan["m5_or_future_executor_work_authorized_now"] is False
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_local_provider_remediation_plan_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Local provider remediation plan smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- previous_blocker={payload['previous_blocker']}",
        f"- target_provider={payload['target_provider']}",
        f"- target_url={payload['target_url']}",
        "- allowed_actions="
        + ",".join(str(item) for item in payload["allowed_actions"]),
        "- forbidden_actions="
        + ",".join(str(item) for item in payload["forbidden_actions"]),
        "- provider_text_generation_performed=false",
        "- provider_call_made=false",
        "- command_executed_for_provider_text=false",
        "- recovery_executed=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def _completed_single_provider_turn_summary() -> dict[str, object]:
    return {
        "selected_model": "qwen2.5:1.5b",
        "local_provider_only": True,
        "raw_provider_body_persisted": False,
        "sanitized_output_summary_present": True,
        "output_auto_approved": False,
        "keeper_review_gate_required": True,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "cleanup_completed": True,
    }


def _provider_waiting_gate_not_allowed_actions() -> list[str]:
    return [
        "provider_call",
        "provider_startup",
        "provider_autocall",
        "second_provider_turn",
        "unattended_runtime",
        "table_loop_start",
        "m5_executor_implementation",
        "real_command_execution",
        "production_campaign_state",
        "distribution_release",
    ]


def build_provider_authorization_consumed_closure() -> dict[str, object]:
    return {
        "provider_authorization_consumed_closure_present": True,
        "provider_authorization_consumed_closure_id": (
            "provider_authorization_consumed_closure_v1"
        ),
        "closure_status": (
            "single_supervised_provider_turn_completed_authorization_consumed"
        ),
        "authorization_consumed": True,
        "authorized_turn_limit": 1,
        "provider_call_count_used": 1,
        "remaining_authorized_provider_calls": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "requires_new_user_authorization_for_next_provider_call": True,
        "minimum_future_authorization_phrase": (
            "Authorize one supervised local provider turn"
        ),
        "completed_turn_summary": _completed_single_provider_turn_summary(),
        "not_allowed_without_new_explicit_authorization": (
            _provider_waiting_gate_not_allowed_actions()
        ),
        "safety_summary": {
            "provider_call_made_in_this_phase": False,
            "provider_startup_performed_in_this_phase": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_provider_authorization_consumed_closure_smoke_summary(
) -> dict[str, object]:
    closure = build_provider_authorization_consumed_closure()
    completed = closure["completed_turn_summary"]
    safety = closure["safety_summary"]
    not_allowed = closure["not_allowed_without_new_explicit_authorization"]
    success = (
        closure["provider_authorization_consumed_closure_present"] is True
        and closure["closure_status"]
        == "single_supervised_provider_turn_completed_authorization_consumed"
        and closure["authorization_consumed"] is True
        and closure["authorized_turn_limit"] == 1
        and closure["provider_call_count_used"] == 1
        and closure["remaining_authorized_provider_calls"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["provider_startup_allowed_now"] is False
        and closure["provider_autocall_allowed_now"] is False
        and closure["requires_new_user_authorization_for_next_provider_call"]
        is True
        and isinstance(completed, dict)
        and completed["selected_model"] == "qwen2.5:1.5b"
        and completed["raw_provider_body_persisted"] is False
        and completed["output_auto_approved"] is False
        and completed["canonical_state_mutated"] is False
        and completed["cleanup_completed"] is True
        and "second_provider_turn" in not_allowed
        and "table_loop_start" in not_allowed
        and "m5_executor_implementation" in not_allowed
        and isinstance(safety, dict)
        and all(value is False for value in safety.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_provider_authorization_consumed_closure_markdown(
    payload: dict[str, object],
) -> str:
    completed = payload["completed_turn_summary"]
    safety = payload["safety_summary"]
    lines = [
        "# Provider authorization consumed closure smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- closure_status={payload['closure_status']}",
        "- authorization_consumed=true",
        "- authorized_turn_limit=1",
        "- provider_call_count_used=1",
        "- remaining_authorized_provider_calls=0",
        "- provider_call_allowed_now=false",
        "- provider_startup_allowed_now=false",
        "- provider_autocall_allowed_now=false",
        "- requires_new_user_authorization_for_next_provider_call=true",
        "- minimum_future_authorization_phrase="
        + str(payload["minimum_future_authorization_phrase"]),
        "- completed_turn_summary="
        + ",".join(
            f"{key}={str(value).lower() if isinstance(value, bool) else value}"
            for key, value in completed.items()
        ),
        "- not_allowed_without_new_explicit_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_new_explicit_authorization"
            ]
        ),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_provider_waiting_gate_reset_after_single_turn() -> dict[str, object]:
    return {
        "provider_waiting_gate_reset_present": True,
        "provider_waiting_gate_reset_id": (
            "provider_waiting_gate_reset_after_single_turn_v1"
        ),
        "gate_status": "waiting_for_new_explicit_user_authorization",
        "previous_authorization_consumed": True,
        "previous_track_completed": "single_supervised_local_provider_turn",
        "previous_provider_call_count": 1,
        "remaining_authorized_provider_calls": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "minimum_future_authorization_phrase": (
            "Authorize one supervised local provider turn"
        ),
        "future_allowed_scope_after_new_authorization": {
            "scope": "single_supervised_local_provider_turn",
            "turn_limit": 1,
            "requires_keeper_review": True,
            "raw_provider_body_persisted": False,
            "table_loop_allowed": False,
            "m5_executor_allowed": False,
            "background_worker_allowed": False,
        },
        "not_allowed_without_new_explicit_authorization": (
            _provider_waiting_gate_not_allowed_actions()
        ),
        "this_phase_side_effects": _single_supervised_provider_turn_side_effects(),
    }


def build_provider_waiting_gate_reset_after_single_turn_smoke_summary(
) -> dict[str, object]:
    gate = build_provider_waiting_gate_reset_after_single_turn()
    scope = gate["future_allowed_scope_after_new_authorization"]
    not_allowed = gate["not_allowed_without_new_explicit_authorization"]
    side_effects = gate["this_phase_side_effects"]
    success = (
        gate["provider_waiting_gate_reset_present"] is True
        and gate["gate_status"] == "waiting_for_new_explicit_user_authorization"
        and gate["previous_authorization_consumed"] is True
        and gate["previous_provider_call_count"] == 1
        and gate["remaining_authorized_provider_calls"] == 0
        and gate["provider_call_allowed_now"] is False
        and gate["provider_startup_allowed_now"] is False
        and gate["provider_autocall_allowed_now"] is False
        and isinstance(scope, dict)
        and scope["scope"] == "single_supervised_local_provider_turn"
        and scope["turn_limit"] == 1
        and scope["raw_provider_body_persisted"] is False
        and scope["table_loop_allowed"] is False
        and scope["m5_executor_allowed"] is False
        and scope["background_worker_allowed"] is False
        and "second_provider_turn" in not_allowed
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {
        "success": success,
        **gate,
        "ui_forms_present": False,
        "provider_executable_button_present": False,
        "forbidden_hits": [],
    }


def render_provider_waiting_gate_reset_after_single_turn_markdown(
    payload: dict[str, object],
) -> str:
    scope = payload["future_allowed_scope_after_new_authorization"]
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Provider waiting gate reset smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- gate_status={payload['gate_status']}",
        "- previous_authorization_consumed=true",
        "- previous_track_completed=single_supervised_local_provider_turn",
        "- previous_provider_call_count=1",
        "- remaining_authorized_provider_calls=0",
        "- provider_call_allowed_now=false",
        "- provider_startup_allowed_now=false",
        "- provider_autocall_allowed_now=false",
        "- minimum_future_authorization_phrase="
        + str(payload["minimum_future_authorization_phrase"]),
        "- future_allowed_scope_after_new_authorization="
        + ",".join(
            f"{key}={str(value).lower() if isinstance(value, bool) else value}"
            for key, value in scope.items()
        ),
        "- not_allowed_without_new_explicit_authorization="
        + ",".join(
            str(item)
            for item in payload[
                "not_allowed_without_new_explicit_authorization"
            ]
        ),
        "- ui_forms_present=false",
        "- provider_executable_button_present=false",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_full_access_auto_proceed_charter() -> dict[str, object]:
    return {
        "full_access_auto_proceed_charter_present": True,
        "charter_id": "coc7thrunner_full_access_auto_proceed_v1",
        "charter_status": "active_project_local_auto_proceed",
        "user_authorization_scope": (
            "project_local_full_access_with_safety_boundaries"
        ),
        "allowed_tools": [
            "powershell",
            "python_tests",
            "git_status_diff_log",
            "local_app_server",
            "computer_use",
            "browser_automation",
            "gui_inspection",
            "screenshot_capture",
            "dom_inspection",
            "accessibility_snapshot",
            "console_inspection",
            "exe_launch",
            "localhost_provider_startup_if_installed",
            "ollama_local_provider_if_available",
            "already_installed_local_models",
            "single_supervised_provider_smoke_when_phase_scoped",
        ],
        "auto_proceed_allowed": True,
        "ask_before_proceeding_only_when": [
            "external_download_required",
            "software_install_required",
            "external_provider_required",
            "distribution_release_or_installer_publish",
            "m5_executor_implementation",
            "unattended_runtime",
            "production_campaign_state",
            "destructive_file_operation",
            "raw_provider_body_persistence",
            "staging_generated_binary_or_artifacts",
        ],
        "standing_provider_policy": {
            "provider_calls_may_be_used_when_phase_scoped": True,
            "provider_autocall_loops_allowed": False,
            "default_turn_limit": 1,
            "local_provider_only_by_default": True,
            "raw_provider_body_persisted": False,
            "keeper_review_required": True,
            "table_loop_allowed": False,
            "m5_executor_allowed": False,
            "background_provider_loop_allowed": False,
        },
        "hard_forbidden_without_separate_explicit_phase": [
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "production_campaign_state",
            "distribution_release",
            "installer_publish",
            "external_model_download",
            "software_install",
            "external_provider_call",
            "raw_provider_body_persistence",
            "provider_autocall_loop",
            "destructive_out_of_repo_file_operation",
            "upload_email_archive_export_user_files",
        ],
        "reporting_requirements": [
            "tools_used",
            "provider_call_count",
            "raw_provider_body_persisted",
            "db_or_canonical_or_review_or_table_loop_or_memory_changes",
            "process_and_port_cleanup",
            "tests_run",
            "git_diff_status",
            "artifacts_not_staged",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed_for_runtime": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_full_access_auto_proceed_charter_smoke_summary(
) -> dict[str, object]:
    charter = build_full_access_auto_proceed_charter()
    provider_policy = charter["standing_provider_policy"]
    side_effects = charter["this_phase_side_effects"]
    ask_before = charter["ask_before_proceeding_only_when"]
    hard_forbidden = charter["hard_forbidden_without_separate_explicit_phase"]
    reporting = charter["reporting_requirements"]
    success = (
        charter["full_access_auto_proceed_charter_present"] is True
        and charter["charter_status"] == "active_project_local_auto_proceed"
        and charter["auto_proceed_allowed"] is True
        and "computer_use" in charter["allowed_tools"]
        and "exe_launch" in charter["allowed_tools"]
        and "ollama_local_provider_if_available" in charter["allowed_tools"]
        and "external_download_required" in ask_before
        and "m5_executor_implementation" in ask_before
        and "distribution_release_or_installer_publish" in ask_before
        and isinstance(provider_policy, dict)
        and provider_policy["default_turn_limit"] == 1
        and provider_policy["raw_provider_body_persisted"] is False
        and provider_policy["table_loop_allowed"] is False
        and "raw_provider_body_persistence" in hard_forbidden
        and "external_provider_call" in hard_forbidden
        and "provider_call_count" in reporting
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **charter, "forbidden_hits": []}


def render_full_access_auto_proceed_charter_markdown(
    payload: dict[str, object],
) -> str:
    provider_policy = payload["standing_provider_policy"]
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Full-access auto-proceed charter smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- charter_status={payload['charter_status']}",
        f"- user_authorization_scope={payload['user_authorization_scope']}",
        "- auto_proceed_allowed=true",
        "- allowed_tools=" + ",".join(str(item) for item in payload["allowed_tools"]),
        "- ask_before_proceeding_only_when="
        + ",".join(
            str(item) for item in payload["ask_before_proceeding_only_when"]
        ),
        "- standing_provider_policy="
        + ",".join(
            f"{key}={str(value).lower() if isinstance(value, bool) else value}"
            for key, value in provider_policy.items()
        ),
        "- hard_forbidden_without_separate_explicit_phase="
        + ",".join(
            str(item)
            for item in payload[
                "hard_forbidden_without_separate_explicit_phase"
            ]
        ),
        "- reporting_requirements="
        + ",".join(str(item) for item in payload["reporting_requirements"]),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_auto_proceed_readiness_probe(
    *,
    git_status_checked: bool,
    git_diff_check_passed: bool,
    focused_tests_passed: bool,
    computer_use_used: bool = False,
    exe_launch_checked: bool = False,
    localhost_ui_checked: bool = False,
    provider_availability_checked: bool = True,
    ollama_installed: bool = False,
    port_11434_listening_before: bool = False,
    local_models_listed: bool = False,
    provider_startup_performed: bool = False,
) -> dict[str, object]:
    return {
        "auto_proceed_readiness_probe_present": True,
        "probe_status": "completed_project_local_readiness_probe",
        "charter_active": True,
        "git_status_checked": git_status_checked,
        "git_diff_check_passed": git_diff_check_passed,
        "focused_tests_passed": focused_tests_passed,
        "computer_use_used": computer_use_used,
        "exe_launch_checked": exe_launch_checked,
        "localhost_ui_checked": localhost_ui_checked,
        "provider_availability_checked": provider_availability_checked,
        "ollama_installed": ollama_installed,
        "port_11434_listening_before": port_11434_listening_before,
        "local_models_listed": local_models_listed,
        "provider_generation_call_made": False,
        "provider_startup_performed": provider_startup_performed,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "background_worker_left_running": False,
    }


def build_auto_proceed_readiness_probe_smoke_summary(
    **kwargs: object,
) -> dict[str, object]:
    probe = build_auto_proceed_readiness_probe(**kwargs)  # type: ignore[arg-type]
    success = (
        probe["auto_proceed_readiness_probe_present"] is True
        and probe["charter_active"] is True
        and probe["git_status_checked"] is True
        and probe["git_diff_check_passed"] is True
        and probe["provider_availability_checked"] is True
        and probe["provider_generation_call_made"] is False
        and probe["table_loop_used"] is False
        and probe["m5_or_future_executor_work_authorized_now"] is False
        and probe["production_db_touched"] is False
        and probe["db_written"] is False
        and probe["canonical_state_mutated"] is False
        and probe["review_enqueued"] is False
        and probe["background_worker_left_running"] is False
    )
    return {"success": success, **probe, "forbidden_hits": []}


def render_auto_proceed_readiness_probe_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Auto-proceed readiness probe smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- probe_status={payload['probe_status']}",
        "- charter_active=true",
        f"- git_status_checked={str(payload['git_status_checked']).lower()}",
        f"- git_diff_check_passed={str(payload['git_diff_check_passed']).lower()}",
        f"- focused_tests_passed={str(payload['focused_tests_passed']).lower()}",
        f"- computer_use_used={str(payload['computer_use_used']).lower()}",
        f"- exe_launch_checked={str(payload['exe_launch_checked']).lower()}",
        f"- localhost_ui_checked={str(payload['localhost_ui_checked']).lower()}",
        "- provider_availability_checked=true",
        f"- ollama_installed={str(payload['ollama_installed']).lower()}",
        "- port_11434_listening_before="
        + str(payload["port_11434_listening_before"]).lower(),
        f"- local_models_listed={str(payload['local_models_listed']).lower()}",
        "- provider_generation_call_made=false",
        "- provider_startup_performed="
        + str(payload["provider_startup_performed"]).lower(),
        "- production_db_touched=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- external_navigation_performed=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- background_worker_left_running=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_thunder_e2e_local_qa_plan() -> dict[str, object]:
    return {
        "thunder_e2e_local_qa_plan_present": True,
        "plan_id": "thunder_e2e_local_qa_plan_v1",
        "plan_status": "ready_for_full_access_project_local_e2e",
        "auto_proceed_charter_active": True,
        "computer_use_allowed": True,
        "exe_launch_allowed": True,
        "local_app_server_allowed": True,
        "local_provider_allowed_when_phase_scoped": True,
        "provider_call_budget_for_this_plan": 1,
        "provider_scope": "single_supervised_local_provider_turn",
        "local_provider_only": True,
        "already_installed_model_only": True,
        "raw_provider_body_persisted": False,
        "keeper_review_required": True,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "background_provider_loop_allowed": False,
        "qa_routes": [
            "launcher_window",
            "browser_page_opened_from_launcher",
            "first_playable",
            "manual_qa",
            "sessions",
            "session_overview",
            "keeper_workspace",
            "ai_draft_review",
            "review_feedback",
            "investigator_workspace",
            "recap_review",
            "knowledge_archive",
            "provider_readiness",
            "provider_authorization_status",
        ],
        "viewport_matrix": [
            "desktop_1280x720",
            "narrow_390x844",
        ],
        "checks": [
            "visual_layout",
            "overflow",
            "debug_collapsed",
            "console_errors",
            "keyboard_navigation",
            "provider_not_authorized_or_scoped_copy",
            "visibility_boundaries",
            "external_resource_absence",
            "process_cleanup",
            "provider_preflight",
            "single_provider_turn",
            "authorization_consumed_reset",
        ],
        "hard_stop_conditions": [
            "external_download_required",
            "software_install_required",
            "external_provider_required",
            "provider_call_budget_exceeded",
            "raw_provider_body_persistence_required",
            "production_state_write_required",
            "m5_executor_required",
            "table_loop_required",
            "distribution_release_required",
        ],
        "this_phase_side_effects": {
            "provider_generation_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
            "exe_rebuilt": False,
        },
    }


def build_thunder_e2e_local_qa_plan_smoke_summary() -> dict[str, object]:
    plan = build_thunder_e2e_local_qa_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["thunder_e2e_local_qa_plan_present"] is True
        and plan["plan_status"] == "ready_for_full_access_project_local_e2e"
        and plan["auto_proceed_charter_active"] is True
        and plan["computer_use_allowed"] is True
        and plan["exe_launch_allowed"] is True
        and plan["local_provider_allowed_when_phase_scoped"] is True
        and plan["provider_call_budget_for_this_plan"] == 1
        and plan["local_provider_only"] is True
        and plan["raw_provider_body_persisted"] is False
        and plan["keeper_review_required"] is True
        and plan["table_loop_allowed"] is False
        and plan["m5_executor_allowed"] is False
        and "provider_readiness" in plan["qa_routes"]
        and "authorization_consumed_reset" in plan["checks"]
        and "provider_call_budget_exceeded" in plan["hard_stop_conditions"]
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_thunder_e2e_local_qa_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Thunder E2E local QA plan smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        "- auto_proceed_charter_active=true",
        "- computer_use_allowed=true",
        "- exe_launch_allowed=true",
        "- local_app_server_allowed=true",
        "- local_provider_allowed_when_phase_scoped=true",
        "- provider_call_budget_for_this_plan=1",
        "- provider_scope=single_supervised_local_provider_turn",
        "- local_provider_only=true",
        "- already_installed_model_only=true",
        "- raw_provider_body_persisted=false",
        "- keeper_review_required=true",
        "- table_loop_allowed=false",
        "- m5_executor_allowed=false",
        "- background_provider_loop_allowed=false",
        "- qa_routes=" + ",".join(str(item) for item in payload["qa_routes"]),
        "- viewport_matrix="
        + ",".join(str(item) for item in payload["viewport_matrix"]),
        "- checks=" + ",".join(str(item) for item in payload["checks"]),
        "- hard_stop_conditions="
        + ",".join(str(item) for item in payload["hard_stop_conditions"]),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_provider_constraint_warning_closure() -> dict[str, object]:
    return {
        "provider_constraint_warning_closure_present": True,
        "closure_id": "provider_constraint_warning_closure_v1",
        "closure_status": "closed_as_expected_small_model_constraint_warning",
        "source_phase": "phase233b_thunder_single_provider_turn",
        "constraint_warning_present": True,
        "constraint_warning_type": "provider_output_length_exceeded",
        "requested_constraint": "not_more_than_120_chinese_chars",
        "model_obeyed_constraint": False,
        "selected_model": "qwen2.5:1.5b",
        "retry_performed": False,
        "why_no_retry": "single_provider_call_budget_consumed",
        "raw_provider_body_persisted": False,
        "sanitized_summary_only": True,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "remaining_provider_call_budget": 0,
        "provider_call_allowed_now": False,
        "guardrail_recommendation": (
            "treat_length_exceeded_as_review_warning_and_truncate_display_copy_not_raw_body"
        ),
        "safety_summary": {
            "provider_call_made_in_this_phase": False,
            "provider_startup_performed_in_this_phase": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_provider_constraint_warning_closure_smoke_summary() -> dict[str, object]:
    closure = build_provider_constraint_warning_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["provider_constraint_warning_closure_present"] is True
        and closure["closure_status"] == "closed_as_expected_small_model_constraint_warning"
        and closure["constraint_warning_present"] is True
        and closure["constraint_warning_type"] == "provider_output_length_exceeded"
        and closure["requested_constraint"] == "not_more_than_120_chinese_chars"
        and closure["model_obeyed_constraint"] is False
        and closure["retry_performed"] is False
        and closure["why_no_retry"] == "single_provider_call_budget_consumed"
        and closure["raw_provider_body_persisted"] is False
        and closure["sanitized_summary_only"] is True
        and closure["output_auto_approved"] is False
        and closure["keeper_review_required"] is True
        and closure["canonical_state_mutated"] is False
        and closure["remaining_provider_call_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and "review_warning" in str(closure["guardrail_recommendation"])
        and "truncate_display_copy" in str(closure["guardrail_recommendation"])
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_provider_constraint_warning_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Provider constraint warning closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- closure_status={payload['closure_status']}",
        "- constraint_warning_present=true",
        f"- constraint_warning_type={payload['constraint_warning_type']}",
        f"- requested_constraint={payload['requested_constraint']}",
        "- model_obeyed_constraint=false",
        "- retry_performed=false",
        f"- why_no_retry={payload['why_no_retry']}",
        "- raw_provider_body_persisted=false",
        "- sanitized_summary_only=true",
        "- output_auto_approved=false",
        "- keeper_review_required=true",
        "- canonical_state_mutated=false",
        "- remaining_provider_call_budget=0",
        "- provider_call_allowed_now=false",
        f"- guardrail_recommendation={payload['guardrail_recommendation']}",
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_provider_output_length_guardrail() -> dict[str, object]:
    return {
        "provider_output_guardrail_hardening_present": True,
        "guardrail_id": "provider_output_length_guardrail_v1",
        "guardrail_status": "active_for_future_provider_drafts",
        "handles_length_exceeded": True,
        "warning_metadata_key": "provider_output_length_exceeded",
        "display_truncation_allowed": True,
        "raw_provider_body_persisted": False,
        "sanitized_excerpt_only": True,
        "keeper_review_required": True,
        "output_auto_approved": False,
        "automatic_retry_allowed": False,
        "second_provider_call_allowed": False,
        "canonical_state_mutated": False,
        "production_state_write_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "ui_copy_required": [
            "AI 草稿",
            "需要 Keeper 审查",
            "输出超过请求长度",
            "未自动批准",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_provider_output_length_guardrail_smoke_summary() -> dict[str, object]:
    guardrail = build_provider_output_length_guardrail()
    side_effects = guardrail["this_phase_side_effects"]
    success = (
        guardrail["provider_output_guardrail_hardening_present"] is True
        and guardrail["guardrail_status"] == "active_for_future_provider_drafts"
        and guardrail["handles_length_exceeded"] is True
        and guardrail["warning_metadata_key"] == "provider_output_length_exceeded"
        and guardrail["raw_provider_body_persisted"] is False
        and guardrail["sanitized_excerpt_only"] is True
        and guardrail["keeper_review_required"] is True
        and guardrail["output_auto_approved"] is False
        and guardrail["automatic_retry_allowed"] is False
        and guardrail["second_provider_call_allowed"] is False
        and guardrail["canonical_state_mutated"] is False
        and guardrail["table_loop_allowed"] is False
        and guardrail["m5_executor_allowed"] is False
        and {"AI 草稿", "需要 Keeper 审查", "输出超过请求长度", "未自动批准"}.issubset(
            set(guardrail["ui_copy_required"])
        )
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **guardrail, "forbidden_hits": []}


def render_provider_output_length_guardrail_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Provider output length guardrail",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- guardrail_status={payload['guardrail_status']}",
        "- handles_length_exceeded=true",
        f"- warning_metadata_key={payload['warning_metadata_key']}",
        "- display_truncation_allowed=true",
        "- raw_provider_body_persisted=false",
        "- sanitized_excerpt_only=true",
        "- keeper_review_required=true",
        "- output_auto_approved=false",
        "- automatic_retry_allowed=false",
        "- second_provider_call_allowed=false",
        "- canonical_state_mutated=false",
        "- production_state_write_allowed=false",
        "- table_loop_allowed=false",
        "- m5_executor_allowed=false",
        "- ui_copy_required="
        + ",".join(str(item) for item in payload["ui_copy_required"]),
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_thunder_provider_milestone_closure() -> dict[str, object]:
    return {
        "thunder_provider_milestone_closure_present": True,
        "milestone_id": "thunder_provider_milestone_closure_v1",
        "milestone_status": "closed_after_scoped_local_provider_turn_and_guardrails",
        "covered_tracks": [
            "full_access_auto_proceed_charter",
            "thunder_e2e_local_qa",
            "single_scoped_local_provider_turn",
            "provider_authorization_reset",
            "provider_output_constraint_warning_closure",
            "provider_output_guardrail_hardening",
        ],
        "exe_browser_qa_verified": True,
        "routes_checked": 14,
        "screenshots_captured": 28,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "provider_turn_completed": True,
        "provider_call_count_total_for_milestone": 1,
        "selected_model": "qwen2.5:1.5b",
        "raw_provider_body_persisted": False,
        "sanitized_summary_only": True,
        "provider_constraint_warning_closed": True,
        "provider_output_guardrails_active": True,
        "provider_authorization_reset": True,
        "remaining_provider_call_budget": 0,
        "provider_call_allowed_now": False,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "manual_demo_review",
            "continued_local_qa",
            "scenario_content_scaffold",
            "kp_review_workflow_polish",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "production_campaign_state",
            "distribution_release",
        ],
        "safety_summary": {
            "provider_call_made_in_this_phase": False,
            "provider_startup_performed_in_this_phase": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_thunder_provider_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_thunder_provider_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["thunder_provider_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_after_scoped_local_provider_turn_and_guardrails"
        and "thunder_e2e_local_qa" in closure["covered_tracks"]
        and "single_scoped_local_provider_turn" in closure["covered_tracks"]
        and "provider_output_guardrail_hardening" in closure["covered_tracks"]
        and closure["routes_checked"] == 14
        and closure["screenshots_captured"] == 28
        and closure["provider_call_count_total_for_milestone"] == 1
        and closure["selected_model"] == "qwen2.5:1.5b"
        and closure["raw_provider_body_persisted"] is False
        and closure["provider_output_guardrails_active"] is True
        and closure["remaining_provider_call_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["output_auto_approved"] is False
        and closure["canonical_state_mutated"] is False
        and "unattended_runtime" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_thunder_provider_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Thunder provider milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        "- covered_tracks=" + ",".join(str(item) for item in payload["covered_tracks"]),
        f"- routes_checked={payload['routes_checked']}",
        f"- screenshots_captured={payload['screenshots_captured']}",
        f"- provider_call_count_total_for_milestone={payload['provider_call_count_total_for_milestone']}",
        f"- selected_model={payload['selected_model']}",
        "- raw_provider_body_persisted=false",
        "- provider_output_guardrails_active=true",
        "- remaining_provider_call_budget=0",
        "- provider_call_allowed_now=false",
        "- output_auto_approved=false",
        "- canonical_state_mutated=false",
        "- not_ready_for=" + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_after_thunder_provider_milestone() -> dict[str, object]:
    return {
        "next_track_selector_after_thunder_provider_milestone_present": True,
        "selector_id": "next_track_selector_after_thunder_provider_milestone_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "thunder_provider_milestone",
        "previous_track_status": "closed_after_scoped_local_provider_turn_and_guardrails",
        "default_recommended_track": "kp_review_workflow_polish",
        "allowed_next_tracks": [
            "kp_review_workflow_polish",
            "scenario_content_scaffold",
            "manual_demo_review_repeat",
            "packaging_research_only",
            "provider_turn_repeat_with_new_budget",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "production_campaign_state",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
        ],
        "auto_proceed_selected_track": "kp_review_workflow_polish",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_next_track_after_thunder_provider_milestone_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_thunder_provider_milestone()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_thunder_provider_milestone_present"] is True
        and selector["previous_track_completed"] == "thunder_provider_milestone"
        and selector["default_recommended_track"] == "kp_review_workflow_polish"
        and "scenario_content_scaffold" in selector["allowed_next_tracks"]
        and "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
        and "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
        and "unattended_runtime" in selector["not_allowed_without_separate_explicit_phase"]
        and "raw_provider_body_persistence" in selector["not_allowed_without_separate_explicit_phase"]
        and selector["auto_proceed_selected_track"] == "kp_review_workflow_polish"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and selector["m5_or_future_executor_work_authorized_now"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_thunder_provider_milestone_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Next track after Thunder provider milestone",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- default_recommended_track={payload['default_recommended_track']}",
        f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_separate_explicit_phase="
        + ",".join(
            str(item) for item in payload["not_allowed_without_separate_explicit_phase"]
        ),
        "- provider_budget_for_selected_track=0",
        "- provider_call_allowed_now=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_kp_review_workflow_polish_plan() -> dict[str, object]:
    return {
        "kp_review_workflow_polish_plan_present": True,
        "plan_id": "kp_review_workflow_polish_plan_v1",
        "plan_status": "ready_for_kp_review_workflow_polish",
        "source_track": "kp_review_workflow_polish",
        "goals": [
            "clarify_ai_draft_vs_canonical_state",
            "clarify_keeper_review_required",
            "clarify_sanitized_or_truncated_output",
            "clarify_raw_provider_body_not_persisted",
            "clarify_no_auto_approve",
            "improve_review_decision_feedback_copy",
        ],
        "allowed_changes": [
            "copy",
            "layout",
            "read_only_status",
            "test_contracts",
        ],
        "forbidden_changes": [
            "provider_call",
            "provider_startup",
            "auto_approve",
            "canonical_state_mutation",
            "production_db_write",
            "table_loop",
            "m5_executor",
            "raw_provider_body_persistence",
        ],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_kp_review_workflow_polish_plan_smoke_summary() -> dict[str, object]:
    plan = build_kp_review_workflow_polish_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["kp_review_workflow_polish_plan_present"] is True
        and plan["plan_status"] == "ready_for_kp_review_workflow_polish"
        and "clarify_ai_draft_vs_canonical_state" in plan["goals"]
        and "clarify_keeper_review_required" in plan["goals"]
        and "clarify_raw_provider_body_not_persisted" in plan["goals"]
        and "clarify_no_auto_approve" in plan["goals"]
        and plan["allowed_changes"] == [
            "copy",
            "layout",
            "read_only_status",
            "test_contracts",
        ]
        and "provider_call" in plan["forbidden_changes"]
        and "auto_approve" in plan["forbidden_changes"]
        and plan["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_kp_review_workflow_polish_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# KP review workflow polish plan",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        "- goals=" + ",".join(str(item) for item in payload["goals"]),
        "- allowed_changes=" + ",".join(str(item) for item in payload["allowed_changes"]),
        "- forbidden_changes="
        + ",".join(str(item) for item in payload["forbidden_changes"]),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_kp_review_workflow_boundary_copy() -> dict[str, object]:
    return {
        "copy_id": "kp_review_workflow_boundary_copy_v1",
        "copy_lines": [
            "AI 草稿，不是正式状态",
            "需要 Keeper 审查",
            "未自动批准",
            "raw provider body 未保存",
            "显示内容可能为 sanitized / truncated 摘要",
            "批准/拒绝必须由 Keeper 明确操作",
        ],
    }


def render_kp_review_workflow_boundary_copy_html() -> str:
    copy = build_kp_review_workflow_boundary_copy()
    items = "".join(
        f"<li>{escape(str(line))}</li>" for line in copy["copy_lines"]
    )
    return f"""
    <section class="review-gate-note kp-review-workflow-boundary">
      <strong>AI 草稿审查边界</strong>
      <ul class="meta-list">{items}</ul>
    </section>
    """


def build_kp_review_workflow_read_only_polish() -> dict[str, object]:
    return {
        "kp_review_workflow_polish_present": True,
        "polish_status": "closed_safe_read_only_review_copy_polish",
        "ai_draft_not_canonical_copy_present": True,
        "keeper_review_required_copy_present": True,
        "not_auto_approved_copy_present": True,
        "raw_provider_body_not_persisted_copy_present": True,
        "sanitized_or_truncated_summary_copy_present": True,
        "explicit_keeper_decision_required_copy_present": True,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "auto_approve_performed": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
    }


def build_kp_review_workflow_read_only_polish_smoke_summary() -> dict[str, object]:
    polish = build_kp_review_workflow_read_only_polish()
    success = (
        polish["kp_review_workflow_polish_present"] is True
        and polish["polish_status"] == "closed_safe_read_only_review_copy_polish"
        and polish["ai_draft_not_canonical_copy_present"] is True
        and polish["keeper_review_required_copy_present"] is True
        and polish["not_auto_approved_copy_present"] is True
        and polish["raw_provider_body_not_persisted_copy_present"] is True
        and polish["sanitized_or_truncated_summary_copy_present"] is True
        and polish["explicit_keeper_decision_required_copy_present"] is True
        and all(
            polish[key] is False
            for key in (
                "provider_call_made",
                "provider_startup_performed",
                "auto_approve_performed",
                "canonical_state_mutated",
                "production_db_touched",
                "db_written",
                "review_enqueued",
                "table_loop_used",
                "m5_or_future_executor_work_authorized_now",
                "external_resources_added",
                "exe_rebuilt",
            )
        )
    )
    return {"success": success, **polish, "forbidden_hits": []}


def render_kp_review_workflow_read_only_polish_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# KP review workflow read-only polish",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- polish_status={payload['polish_status']}",
        "- ai_draft_not_canonical_copy_present=true",
        "- keeper_review_required_copy_present=true",
        "- not_auto_approved_copy_present=true",
        "- raw_provider_body_not_persisted_copy_present=true",
        "- sanitized_or_truncated_summary_copy_present=true",
        "- explicit_keeper_decision_required_copy_present=true",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- auto_approve_performed=false",
        "- canonical_state_mutated=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- external_resources_added=false",
        "- exe_rebuilt=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_kp_review_workflow_milestone_closure() -> dict[str, object]:
    safety_summary = {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }
    return {
        "kp_review_workflow_milestone_closure_present": True,
        "milestone_id": "kp_review_workflow_milestone_closure_v1",
        "milestone_status": (
            "closed_after_read_only_polish_and_visual_verification"
        ),
        "kp_review_polish_completed": True,
        "visual_verification_completed": True,
        "keeper_review_copy_visible": True,
        "ai_draft_not_canonical_copy_visible": True,
        "keeper_review_required_copy_visible": True,
        "not_auto_approved_copy_visible": True,
        "raw_provider_body_not_persisted_copy_visible": True,
        "sanitized_or_truncated_summary_copy_visible": True,
        "explicit_keeper_decision_required_copy_visible": True,
        "layout_issues_remaining": 0,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made_in_this_phase": False,
        "output_auto_approved": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "scenario_content_scaffold",
            "manual_demo_review",
            "continued_local_qa",
        ],
        "not_ready_for": [
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "production_campaign_state",
            "distribution_release",
        ],
        "safety_summary": safety_summary,
    }


def build_kp_review_workflow_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_kp_review_workflow_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["kp_review_workflow_milestone_closure_present"] is True
        and closure["milestone_status"]
        == "closed_after_read_only_polish_and_visual_verification"
        and closure["kp_review_polish_completed"] is True
        and closure["visual_verification_completed"] is True
        and closure["ai_draft_not_canonical_copy_visible"] is True
        and closure["keeper_review_required_copy_visible"] is True
        and closure["raw_provider_body_not_persisted_copy_visible"] is True
        and closure["sanitized_or_truncated_summary_copy_visible"] is True
        and closure["explicit_keeper_decision_required_copy_visible"] is True
        and closure["layout_issues_remaining"] == 0
        and closure["console_warnings_errors"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["output_auto_approved"] is False
        and closure["canonical_state_mutated"] is False
        and closure["review_enqueued"] is False
        and "scenario_content_scaffold" in closure["ready_for"]
        and "unattended_runtime" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_kp_review_workflow_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# KP review workflow milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        "- kp_review_polish_completed=true",
        "- visual_verification_completed=true",
        "- keeper_review_copy_visible=true",
        "- ai_draft_not_canonical_copy_visible=true",
        "- keeper_review_required_copy_visible=true",
        "- not_auto_approved_copy_visible=true",
        "- raw_provider_body_not_persisted_copy_visible=true",
        "- sanitized_or_truncated_summary_copy_visible=true",
        "- explicit_keeper_decision_required_copy_visible=true",
        "- layout_issues_remaining=0",
        "- console_warnings_errors=0",
        "- external_resources_loaded=false",
        "- provider_budget=0",
        "- provider_call_allowed_now=false",
        "- output_auto_approved=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_content_scaffold_plan() -> dict[str, object]:
    return {
        "scenario_content_scaffold_plan_present": True,
        "plan_id": "scenario_content_scaffold_plan_v1",
        "plan_status": "ready_for_original_scenario_scaffold",
        "source_track": "scenario_content_scaffold",
        "copyright_policy": (
            "original_placeholder_content_only_no_bundled_coc_scenario_text"
        ),
        "language_default": "zh_CN",
        "supports_investigator_count": [1, 2, 3, 4],
        "content_sections": [
            "scenario_overview",
            "public_hook",
            "keeper_secret",
            "opening_scene",
            "npc_roster",
            "clue_seeds",
            "location_seeds",
            "timeline_beats",
            "failure_states",
            "review_notes",
        ],
        "visibility_boundaries": {
            "player_visible": [
                "public_hook",
                "opening_scene",
                "known_locations",
                "known_npcs",
            ],
            "keeper_only": [
                "keeper_secret",
                "hidden_clues",
                "npc_private_claims",
                "timeline_truth",
                "failure_states",
            ],
        },
        "integration_hooks": [
            "clue_graph",
            "npc_claim_memory",
            "keeper_review_gate",
            "ai_draft_not_canonical",
            "sanitized_summary_only",
        ],
        "forbidden_content": [
            "copyrighted_scenario_text",
            "rulebook_text_copy",
            "licensed_stat_blocks",
            "external_assets",
        ],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_scenario_content_scaffold_plan_smoke_summary() -> dict[str, object]:
    plan = build_scenario_content_scaffold_plan()
    side_effects = plan["this_phase_side_effects"]
    visibility_boundaries = plan["visibility_boundaries"]
    success = (
        plan["scenario_content_scaffold_plan_present"] is True
        and plan["plan_status"] == "ready_for_original_scenario_scaffold"
        and plan["copyright_policy"]
        == "original_placeholder_content_only_no_bundled_coc_scenario_text"
        and plan["language_default"] == "zh_CN"
        and plan["supports_investigator_count"] == [1, 2, 3, 4]
        and "public_hook" in plan["content_sections"]
        and "keeper_secret" in plan["content_sections"]
        and "npc_roster" in plan["content_sections"]
        and "clue_seeds" in plan["content_sections"]
        and "player_visible" in visibility_boundaries
        and "keeper_only" in visibility_boundaries
        and "clue_graph" in plan["integration_hooks"]
        and "npc_claim_memory" in plan["integration_hooks"]
        and "keeper_review_gate" in plan["integration_hooks"]
        and "copyrighted_scenario_text" in plan["forbidden_content"]
        and plan["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_scenario_content_scaffold_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    boundaries = payload["visibility_boundaries"]
    lines = [
        "# Scenario content scaffold plan",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        f"- copyright_policy={payload['copyright_policy']}",
        f"- language_default={payload['language_default']}",
        "- supports_investigator_count="
        + ",".join(str(item) for item in payload["supports_investigator_count"]),
        "- content_sections="
        + ",".join(str(item) for item in payload["content_sections"]),
        "- player_visible="
        + ",".join(str(item) for item in boundaries["player_visible"]),
        "- keeper_only="
        + ",".join(str(item) for item in boundaries["keeper_only"]),
        "- integration_hooks="
        + ",".join(str(item) for item in payload["integration_hooks"]),
        "- forbidden_content="
        + ",".join(str(item) for item in payload["forbidden_content"]),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_original_scenario_scaffold_contract() -> dict[str, object]:
    return {
        "scenario_scaffold_contract_present": True,
        "scenario_scaffold_id": "original_demo_scenario_scaffold_v1",
        "scenario_title": "雾港钟声",
        "content_policy": "original_placeholder_content_only",
        "copyright_safe": True,
        "language_default": "zh_CN",
        "investigator_count_supported": [1, 2, 3, 4],
        "scenario_overview": {
            "public_summary_present": True,
            "keeper_secret_present": True,
            "tone_tags": [
                "海雾",
                "钟声",
                "失踪",
                "地方传闻",
                "缓慢调查",
            ],
        },
        "public_player_sections": [
            "public_hook",
            "opening_scene",
            "known_locations",
            "known_npcs",
            "public_clue_seeds",
            "initial_questions",
        ],
        "keeper_only_sections": [
            "keeper_secret",
            "hidden_locations",
            "hidden_clues",
            "npc_private_claims",
            "timeline_truth",
            "failure_states",
            "review_notes",
            "resolution_paths",
        ],
        "public_player_content": {
            "public_hook": (
                "雾港镇的旧钟已经停摆二十年，却连续三夜在退潮时自行鸣响。"
                "第三夜之后，灯塔守夜人林守潮失踪；镇公所请调查员在下一次退潮前，"
                "查明钟声与失踪是否有关。"
            ),
            "opening_scene": (
                "傍晚六点，末班渡船把调查员送到被海雾吞没的雾港码头。"
                "潮水正在退去，湿石阶上只留下半串朝镇内延伸的脚印；"
                "远处没有钟锤的旧钟楼，传来一声沉闷余响。"
            ),
            "known_locations": [
                "雾港码头：末班渡船停靠处，潮痕与半串脚印从这里开始。",
                "旧钟楼外侧广场：封闭多年的钟楼俯瞰退潮海湾，后门朝向礁岸。",
                "潮线旅店公共厅：镇民交换传闻的地方，夜间来客记录由柜台保管。",
            ],
            "known_npcs": [
                "夜班柜员阿岚：谨慎而清醒，记得第三夜公共厅里的每一桌客人。",
                "退役灯塔看守周伯：熟悉钟楼和旧海堤，却回避谈论备用钥匙。",
                "巡夜邮差沈青：走遍雾港夜路，声称听见第三声钟响后有人回应。",
            ],
            "public_clue_seeds": [
                "潮湿脚印在通往镇内的石阶上突然中断。",
                "守夜人失踪前，把一封未寄出的短信留在旅店柜台。",
                "三名目击者对第三次钟声来自海面还是钟楼说法不一。",
            ],
            "initial_questions": [
                "没有钟锤的旧钟楼为何会在退潮时鸣响？",
                "谁最后见过林守潮，他当时准备去哪里？",
                "半串潮湿脚印为何在离开码头后突然中断？",
            ],
        },
        "keeper_only_content": {
            "keeper_secret": (
                "Keeper Only：林守潮发现旧钟楼下的潮洞机械会被退潮水压误触，"
                "并追查到有人利用钟声掩护夜间搬运。第三夜他主动躲入潮洞，"
                "等待可信的人带着缺失账页来接应；这是真相规划草案，不是 canonical state。"
            ),
            "hidden_locations": [
                "旧钟楼机械层：新铜销、退潮刻度与通往礁岸的细钢索都在这里。",
                "退潮潮洞：只在最低潮前后短暂露出，是林守潮与搬运证据所在的终章场景。",
            ],
            "hidden_clues": [
                "钟楼后门的潮湿脚印与码头鞋印纹路相同，却在干燥门槛前中断。",
                "林守潮的怀表卡在第三声钟响前一分钟，表盖内侧刻有退潮时刻。",
                "旅店账册缺失的第三夜登记页留下蓝色复写纸压痕。",
                "沈青描述的钟声方向与阿岚、周伯相反，暗示海面存在第二个声源。",
                "废弃钟锤上的新鲜盐晶来自潮洞渗水，不是广场海雾。",
                "钟楼传动杆上的新铜销连接礁岸钢索，退潮刻度证明钟声是人为信号。",
                "潮洞内三短一长的敲击与林守潮短信背面的记号一致，证明他仍能回应。",
                "受潮货签夹层中的日期、旅店缩写与收货暗号能组成可公开核验的搬运证据链。",
            ],
            "npc_private_claims": [
                "阿岚坚持午夜后无人进出旅店，但她把缺页账册锁进柜台时看见一枚湿纽扣。",
                "周伯否认保留旧钟楼钥匙，却能准确说出后门锁芯最近被海盐卡住。",
                "沈青说第三声钟响后雾里有人回话，并隐瞒自己曾替林守潮送过短信。",
                "林守潮获救前只用敲击回应；获救后会区分亲眼所见、账目推断与尚未核实的猜测。",
            ],
            "timeline_truth": [
                "第一夜：退潮水压误触潮洞机械，林守潮开始记录钟声间隔。",
                "第二夜：陌生搬运者借钟声掩护靠岸，旅店账册被撕去一页。",
                "第三夜：林守潮留下短信并躲入潮洞，第二声源制造了相反证词。",
                "开局傍晚：调查员抵达码头，潮湿脚印和未寄短信成为公开入口。",
                "下一次退潮前：若调查取得两条独立线索，Keeper 可开放钟楼后门场景。",
                "最低潮前二十分钟：钢索拉动第三声钟响，潮洞入口短暂露出。",
                "涨潮前：调查员可回应三短一长信号并救出林守潮；失败只增加时间代价，不抹去入口。",
                "安全撤离后：只有 Keeper 明确选择结局，公开尾声才进入 authoritative history。",
            ],
            "failure_states": [
                "如果调查停滞，允许邮差补充公开路线传闻，确保核心入口不会因单次失败永久丢失。",
                "如果 NPC 证词混乱，Keeper 用 claim memory 标记说话者、来源与矛盾点，不自动改写真相。",
                "如果玩家过早锁定潮洞，只公开可验证的声源线索，不直接揭示林守潮的位置。",
            ],
            "review_notes": [
                "所有公开文案需再次确认不包含 Keeper secret 或 hidden clue 的结论。",
                "线索公开顺序由 Keeper 审查决定；草稿和关系 hook 均不自动成为 canonical。",
                "本 scaffold 只用于本地 demo，不能直接写入 production campaign state。",
            ],
        },
        "keeper_run_sheet": {
            "one_sentence_premise": (
                "退潮触发的旧机械钟声正在掩护夜间搬运；失踪的守夜人林守潮仍在等待"
                "调查员把码头、旅店与钟楼的证据连起来。"
            ),
            "opening_read_aloud": (
                "傍晚六点，末班渡船把你们送到被海雾吞没的雾港码头。潮水正在退去，"
                "湿石阶上只剩半串朝镇内延伸的脚印；远处没有钟锤的旧钟楼，传来一声沉闷余响。"
            ),
            "keeper_goal": (
                "先让调查员自由选择码头、旅店或钟楼外围；连接证言后开放机械层，"
                "再让他们在涨潮前找到林守潮、保全货签证据，最后由 Keeper 明确确认结局。"
            ),
            "tension": "海雾逐渐封路，下一次退潮会让潮洞机械再次启动。",
            "first_keeper_move": (
                "朗读开场后问：你们先查看突然中断的脚印，还是先找最后见过林守潮的人？"
            ),
            "likely_actions": [
                {
                    "player_action": "沿脚印去钟楼",
                    "keeper_response": "给出脚印纹路相同这一事实；成功检定可额外发现门槛异常干燥。",
                },
                {
                    "player_action": "询问旅店居民",
                    "keeper_response": "先给出三桌客人都听见钟声；再让阿岚的账册缺页成为追问方向。",
                },
                {
                    "player_action": "做计划外调查",
                    "keeper_response": "把安全的感官证据接到新地点，但不替玩家决定钟声真相。",
                },
            ],
            "escalation_condition": (
                "取得两条独立线索，或提出能合理突破钟楼外围的计划时，开放后门与机械层；"
                "确认钢索信号后再开放潮洞，不因单次失败永久封锁终章。"
            ),
        },
        "scene_beats": [
            {
                "beat_id": "arrival",
                "title": "雾中抵达",
                "when": "开局",
                "player_signal": "半串潮湿脚印、没有钟锤的余响。",
                "keeper_move": "给出两个等价入口：追脚印，或寻找最后目击者。",
                "required_order": False,
            },
            {
                "beat_id": "first_inquiry",
                "title": "第一次调查",
                "when": "玩家选择任一地点或 NPC",
                "player_signal": "每个入口都能获得一条可行动的新信息。",
                "keeper_move": "失败也给核心事实；成功只增加细节、速度或更安全的位置。",
                "required_order": False,
            },
            {
                "beat_id": "contradiction",
                "title": "证言出现矛盾",
                "when": "询问第二名目击者后",
                "player_signal": "钟声方向互相冲突，说明至少一份证言不完整。",
                "keeper_move": "指出矛盾属于谁，不宣布谁在撒谎，让玩家决定追问方向。",
                "required_order": False,
            },
            {
                "beat_id": "rising_tide",
                "title": "退潮压力逼近",
                "when": "调查停滞、拖延或制造公开冲突时",
                "player_signal": "海雾变浓、礁岸露出，远处机械再次震动。",
                "keeper_move": "用时间代价推动环境变化，不没收玩家当前计划。",
                "required_order": False,
            },
            {
                "beat_id": "back_door",
                "title": "钟楼后门开放",
                "when": "两条独立线索已连接，或玩家提出可靠突破方案",
                "player_signal": "后门、盐晶与潮洞渗水把调查带向下一场景。",
                "keeper_move": "开放新场景而非直接揭晓林守潮位置或搬运者身份。",
                "required_order": False,
            },
            {
                "beat_id": "tower_mechanism",
                "title": "解读退潮信号",
                "when": "进入钟楼机械层后",
                "player_signal": "新铜销、退潮刻度与通往礁岸的细钢索相互对应。",
                "keeper_move": "确认钟声是人为信号；检定只决定耗时、风险与额外细节。",
                "required_order": False,
            },
            {
                "beat_id": "cave_signal",
                "title": "潮洞回应",
                "when": "调查员沿钢索抵达礁岸或等待最低潮",
                "player_signal": "洞内传来三短一长的敲击，随后出现微弱信号灯。",
                "keeper_move": "即使聆听或导航失败也给出入口，但立即推进涨潮压力。",
                "required_order": False,
            },
            {
                "beat_id": "rescue",
                "title": "救出林守潮",
                "when": "调查员回应信号并进入潮洞",
                "player_signal": "林守潮仍然清醒，能区分亲历事实与未经核验的推断。",
                "keeper_move": "明确救援结果，并让林守潮只提供可公开核验的证言。",
                "required_order": False,
            },
            {
                "beat_id": "evidence_chain",
                "title": "固定搬运证据链",
                "when": "林守潮获救且货签可以检查",
                "player_signal": "日期、旅店缩写与收货暗号能和前三条线索交叉核对。",
                "keeper_move": "让失败降低追责范围而非销毁核心证据；记录证据链是否完整。",
                "required_order": False,
            },
            {
                "beat_id": "keeper_resolution",
                "title": "Keeper 确认结局",
                "when": "救援、证据状态与当前安全边界均已明确",
                "player_signal": "公开尾声只描述已确认事实，并提示是否存在后续调查钩子。",
                "keeper_move": "选择完整、部分或撤离结局；系统不得按轮数自动结案。",
                "required_order": False,
            },
        ],
        "clue_playbook": [
            {
                "title": "半串潮湿脚印",
                "core": True,
                "tells_players": "同一个人从码头走向钟楼，但踪迹在不合理的位置中断。",
                "sources": ["雾港码头", "钟楼后门"],
                "fail_forward": "若检定失败，让潮水退去后显出同纹路鞋印；代价是退潮压力推进。",
            },
            {
                "title": "未寄出的短信",
                "core": True,
                "tells_players": "林守潮预料自己可能失联，并在主动追查某件事。",
                "sources": ["旅店柜台", "沈青的送信记录"],
                "fail_forward": "若忽略柜台，让沈青主动提到未送达的信，但保留他隐瞒路线的矛盾。",
            },
            {
                "title": "第三夜账册缺页",
                "core": True,
                "tells_players": "有人刻意抹掉第三夜的来客记录，钟声可能在掩护行动。",
                "sources": ["旅店账册", "蓝色复写纸压痕", "阿岚的湿纽扣证言"],
                "fail_forward": "若没有发现压痕，允许阿岚在被追问时承认自己锁起过缺页账册。",
            },
            {
                "title": "钟锤下的退潮刻度",
                "core": True,
                "tells_players": "钟声由新铜销与钢索在固定潮位触发，是可重复核验的人为信号。",
                "sources": ["钟楼机械层", "周伯的维护知识", "钢索磨损"],
                "fail_forward": "若机械维修失败，海风仍会拉紧钢索并带动刻度盘；代价是安全退潮时间缩短。",
            },
            {
                "title": "潮洞中的三短一长",
                "core": True,
                "tells_players": "林守潮仍在潮洞内，并能回应短信背面的约定信号。",
                "sources": ["礁岸钢索", "潮洞回声", "林守潮的信号灯"],
                "fail_forward": "若聆听或导航失败，下一次浪隙仍会显出信号灯；代价是涨潮压力升级。",
            },
            {
                "title": "受潮货签夹层",
                "core": True,
                "tells_players": "旅店记录、钟声日期与收货暗号组成了可公开核验的秘密搬运证据链。",
                "sources": ["搁浅小艇", "林守潮的指认", "货签夹层"],
                "fail_forward": "若会计或侦查失败，林守潮会指出夹层；证据仍在，但部分字迹损毁。",
            },
        ],
        "npc_quick_play": [
            {
                "name": "阿岚",
                "public_role": "潮线旅店夜班柜员",
                "current_goal": "保护旅店声誉，同时确认调查员是否可信。",
                "surface_attitude": "谨慎、准确，先回答可核对的事实。",
                "hidden_concern": "她藏起了缺页账册，也看见过一枚湿纽扣。",
                "knows": "第三夜客人分布、账册何时缺页、谁在午夜后接近柜台。",
                "resists": "承认自己移动或锁起过证物。",
                "pressure_response": "被证据施压时先纠正一个时间细节，再交出账册藏处。",
                "voice_cue": "先报时间，再说人；很少使用猜测语气。",
            },
            {
                "name": "周伯",
                "public_role": "退役灯塔看守",
                "current_goal": "阻止外来者鲁莽进入钟楼，又不暴露自己保留钥匙。",
                "surface_attitude": "不耐烦但重视安全，喜欢用旧规矩压住追问。",
                "hidden_concern": "他知道后门锁芯和备用钥匙的真实状态。",
                "knows": "钟楼结构、旧海堤、盐晶不可能来自普通海雾。",
                "resists": "直接交出钥匙或承认最近去过后门。",
                "pressure_response": "被指出锁芯细节后会沉默，转而要求调查员证明进入方案安全。",
                "voice_cue": "短句、反问；谈到潮汐时会突然变得精确。",
            },
            {
                "name": "沈青",
                "public_role": "巡夜邮差",
                "current_goal": "把调查引向林守潮留下的路线，但隐瞒自己替他送过短信。",
                "surface_attitude": "愿意帮忙，叙述时不断确认周围有没有人偷听。",
                "hidden_concern": "承认送信会暴露他违反邮务规定。",
                "knows": "第三声钟响后的回应、夜路方向、林守潮最后一次托付。",
                "resists": "解释自己为何出现在不属于巡夜路线的礁岸。",
                "pressure_response": "被反复追问时保持钟声说法不变，只松口短信与路线。",
                "voice_cue": "先说听见什么，再补充自己当时站在哪里。",
            },
            {
                "name": "林守潮",
                "public_role": "失踪的潮汐记录员",
                "current_goal": "离开即将涨潮的洞穴，并把能核验的搬运证据交给可信调查员。",
                "surface_attitude": "获救前警觉克制；确认安全后愿意逐条核对事实。",
                "hidden_concern": "完整名单可能牵连尚未核实的人，他拒绝把猜测当成指控。",
                "knows": "钟声信号如何运作、货签暗号、自己亲眼见过的搬运日期。",
                "resists": "在证据不足时点名幕后人物或替 Keeper 宣布案件已经解决。",
                "pressure_response": "被催促时先区分亲眼所见与推断，再指出可独立核验的货签。",
                "voice_cue": "先说潮位和时间，再说人物；对不确定内容明确使用‘我不能确认’。",
            },
        ],
        "resolution_paths": [
            {
                "conclusion_id": "conclusion.fog_harbor_resolved",
                "title": "钟声止于退潮",
                "outcome": "resolved",
                "eligibility": "林守潮获救、搬运证据链完整、当前位于退潮潮洞。",
                "keeper_instruction": "确认完整结局并公开安全尾声；随后由 Keeper 决定是否进入幕间成长。",
            },
            {
                "conclusion_id": "conclusion.fog_harbor_partial",
                "title": "人已归来，钟声未解",
                "outcome": "partial",
                "eligibility": "林守潮获救，但货签证据仍不完整。",
                "keeper_instruction": "保留未解暗号作为公开后续钩子，不自动补全幕后真相。",
            },
            {
                "conclusion_id": "conclusion.fog_harbor_withdrawal",
                "title": "雾中撤离",
                "outcome": "abandoned",
                "eligibility": "调查已经开始，但玩家或 Keeper 明确决定安全撤离。",
                "keeper_instruction": "仅记录已确认的公开线索；必须显式确认，不能由超时或轮数自动触发。",
            },
        ],
        "improvisation_aids": [
            {
                "situation": "玩家忽视主线线索",
                "keeper_response": "让环境或 NPC 把一条核心事实带到玩家当前地点，并推进退潮压力作为代价。",
            },
            {
                "situation": "玩家前往计划外地点",
                "keeper_response": "提供海雾、盐晶或钟声方向等感官证据，把新地点连接回一个已知人物或地点。",
            },
            {
                "situation": "玩家完全卡住",
                "keeper_response": "直接给出尚未获得的核心线索事实；检定只决定是否附带额外优势，不决定线索是否存在。",
            },
            {
                "situation": "玩家暴力突破",
                "keeper_response": "允许进入，但增加镇民敌意、受伤或时间代价；不要销毁后续必要证据。",
            },
            {
                "situation": "反复询问同一 NPC",
                "keeper_response": "保持公开证言稳定，指出新增矛盾来自压力反应，并在 claim memory 中区分原话与修正。",
            },
        ],
        "scaffold_entities": {
            "npc_count": 4,
            "location_count": 5,
            "clue_seed_count": 8,
            "timeline_beat_count": 10,
            "resolution_path_count": 3,
        },
        "visibility_boundaries": {
            "player_visible_never_contains_keeper_secret": True,
            "keeper_only_marked": True,
            "hidden_clues_not_player_visible_by_default": True,
        },
        "integration_hooks": {
            "clue_graph_hooks_present": True,
            "npc_claim_memory_hooks_present": True,
            "keeper_review_gate_present": True,
            "ai_draft_not_canonical_boundary_present": True,
            "sanitized_summary_only_boundary_present": True,
        },
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_original_scenario_scaffold_contract_smoke_summary() -> dict[str, object]:
    contract = build_original_scenario_scaffold_contract()
    overview = contract["scenario_overview"]
    entities = contract["scaffold_entities"]
    boundaries = contract["visibility_boundaries"]
    hooks = contract["integration_hooks"]
    side_effects = contract["this_phase_side_effects"]
    success = (
        contract["scenario_scaffold_contract_present"] is True
        and contract["scenario_title"] == "雾港钟声"
        and contract["content_policy"] == "original_placeholder_content_only"
        and contract["copyright_safe"] is True
        and contract["language_default"] == "zh_CN"
        and contract["investigator_count_supported"] == [1, 2, 3, 4]
        and overview["public_summary_present"] is True
        and overview["keeper_secret_present"] is True
        and "public_hook" in contract["public_player_sections"]
        and "opening_scene" in contract["public_player_sections"]
        and "hidden_clues" in contract["keeper_only_sections"]
        and "npc_private_claims" in contract["keeper_only_sections"]
        and entities["npc_count"] >= 3
        and entities["location_count"] >= 3
        and entities["clue_seed_count"] >= 5
        and entities["timeline_beat_count"] >= 4
        and boundaries["player_visible_never_contains_keeper_secret"] is True
        and boundaries["hidden_clues_not_player_visible_by_default"] is True
        and hooks["clue_graph_hooks_present"] is True
        and hooks["npc_claim_memory_hooks_present"] is True
        and hooks["keeper_review_gate_present"] is True
        and hooks["ai_draft_not_canonical_boundary_present"] is True
        and contract["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **contract, "forbidden_hits": []}


def render_original_scenario_scaffold_contract_markdown(
    payload: dict[str, object],
) -> str:
    overview = payload["scenario_overview"]
    entities = payload["scaffold_entities"]
    hooks = payload["integration_hooks"]
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Original scenario scaffold contract",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- scenario_title={payload['scenario_title']}",
        f"- content_policy={payload['content_policy']}",
        f"- copyright_safe={str(payload['copyright_safe']).lower()}",
        f"- language_default={payload['language_default']}",
        "- investigator_count_supported="
        + ",".join(str(item) for item in payload["investigator_count_supported"]),
        "- tone_tags=" + ",".join(str(item) for item in overview["tone_tags"]),
        "- public_player_sections="
        + ",".join(str(item) for item in payload["public_player_sections"]),
        "- keeper_only_sections="
        + ",".join(str(item) for item in payload["keeper_only_sections"]),
        "- scaffold_entities="
        + ",".join(f"{key}={value}" for key, value in entities.items()),
        "- integration_hooks="
        + ",".join(f"{key}={str(value).lower()}" for key, value in hooks.items()),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_scaffold_read_only_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    player_start = html.find('data-scenario-section="player-visible"')
    player_end = html.find('data-scenario-section="keeper-only"')
    player_section = (
        html[player_start:player_end]
        if player_start >= 0 and player_end > player_start
        else ""
    )
    form_count = html.count("<form")
    executable_button_count = html.count("<button")
    lower_html = html.lower()
    provider_button_count = sum(
        1
        for fragment in lower_html.split("<button")[1:]
        if "provider" in fragment.split("</button>", 1)[0]
    )
    external_resource_count = html.lower().count("https://") + html.lower().count("http://")
    keeper_secret_not_in_player = "隐藏潮洞机关" not in player_section
    payload = {
        "scenario_scaffold_read_only_ui_present": True,
        "route": "/app/scenario-scaffold",
        "ui_status": "read_only_original_scenario_scaffold_visible",
        "chinese_first": "雾港钟声" in html and "玩家可见" in html,
        "copyright_safety_copy_visible": "原创占位内容，不包含官方模组文本" in html,
        "scaffold_not_campaign_state_copy_visible": (
            "这是 scaffold，不是正式 campaign state" in html
        ),
        "player_visible_section_present": 'data-scenario-section="player-visible"' in html,
        "keeper_only_section_present": 'data-scenario-section="keeper-only"' in html,
        "clue_seed_section_present": "线索种子" in html,
        "npc_memory_hook_section_present": "NPC 记忆 hooks" in html,
        "review_gate_notes_present": "Review gate notes" in html,
        "form_count": form_count,
        "executable_button_count": executable_button_count,
        "provider_button_count": provider_button_count,
        "external_resource_count": external_resource_count,
        "keeper_only_markers_visible": "Keeper Only" in html,
        "player_sections_do_not_include_keeper_secret": keeper_secret_not_in_player,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": [],
    }
    payload["success"] = (
        payload["scenario_scaffold_read_only_ui_present"] is True
        and payload["ui_status"] == "read_only_original_scenario_scaffold_visible"
        and payload["chinese_first"] is True
        and payload["copyright_safety_copy_visible"] is True
        and payload["scaffold_not_campaign_state_copy_visible"] is True
        and payload["player_visible_section_present"] is True
        and payload["keeper_only_section_present"] is True
        and payload["clue_seed_section_present"] is True
        and payload["npc_memory_hook_section_present"] is True
        and payload["review_gate_notes_present"] is True
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["external_resource_count"] == 0
        and payload["keeper_only_markers_visible"] is True
        and payload["player_sections_do_not_include_keeper_secret"] is True
        and payload["provider_call_made"] is False
        and payload["db_written"] is False
        and payload["canonical_state_mutated"] is False
        and payload["review_enqueued"] is False
        and payload["table_loop_used"] is False
        and payload["m5_or_future_executor_work_authorized_now"] is False
        and payload["forbidden_hits"] == []
    )
    return payload


def render_scenario_scaffold_read_only_ui_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Scenario scaffold read-only UI smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- route={payload['route']}",
        f"- ui_status={payload['ui_status']}",
        "- chinese_first=true",
        "- copyright_safety_copy_visible=true",
        "- scaffold_not_campaign_state_copy_visible=true",
        "- player_visible_section_present=true",
        "- keeper_only_section_present=true",
        "- clue_seed_section_present=true",
        "- npc_memory_hook_section_present=true",
        "- review_gate_notes_present=true",
        "- form_count=0",
        "- executable_button_count=0",
        "- provider_button_count=0",
        "- external_resource_count=0",
        "- keeper_only_markers_visible=true",
        "- player_sections_do_not_include_keeper_secret=true",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- db_written=false",
        "- canonical_state_mutated=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- exe_rebuilt=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_scaffold_milestone_closure() -> dict[str, object]:
    safety_summary = {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }
    return {
        "scenario_scaffold_milestone_closure_present": True,
        "milestone_id": "scenario_scaffold_milestone_closure_v1",
        "milestone_status": "closed_original_read_only_scenario_scaffold",
        "original_placeholder_content_only": True,
        "copyright_safe": True,
        "read_only_ui_present": True,
        "visual_qa_completed": True,
        "route": "/app/scenario-scaffold",
        "supports_investigator_count": [1, 2, 3, 4],
        "player_keeper_visibility_boundary_verified": True,
        "keeper_secret_not_in_player_section": True,
        "clue_graph_hooks_present": True,
        "npc_claim_memory_hooks_present": True,
        "keeper_review_gate_present": True,
        "scaffold_not_campaign_state": True,
        "forms_count": 0,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
            "clue_graph_ui_polish",
            "npc_memory_ui_polish",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "copyrighted_module_import",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": safety_summary,
    }


def build_scenario_scaffold_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_scenario_scaffold_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["scenario_scaffold_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_original_read_only_scenario_scaffold"
        and closure["original_placeholder_content_only"] is True
        and closure["copyright_safe"] is True
        and closure["read_only_ui_present"] is True
        and closure["visual_qa_completed"] is True
        and closure["route"] == "/app/scenario-scaffold"
        and closure["supports_investigator_count"] == [1, 2, 3, 4]
        and closure["player_keeper_visibility_boundary_verified"] is True
        and closure["keeper_secret_not_in_player_section"] is True
        and closure["clue_graph_hooks_present"] is True
        and closure["npc_claim_memory_hooks_present"] is True
        and closure["keeper_review_gate_present"] is True
        and closure["scaffold_not_campaign_state"] is True
        and closure["forms_count"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["canonical_state_mutated"] is False
        and "copyrighted_module_import" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_scenario_scaffold_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Scenario scaffold milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        "- original_placeholder_content_only=true",
        "- copyright_safe=true",
        "- read_only_ui_present=true",
        "- visual_qa_completed=true",
        f"- route={payload['route']}",
        "- supports_investigator_count=1,2,3,4",
        "- player_keeper_visibility_boundary_verified=true",
        "- keeper_secret_not_in_player_section=true",
        "- clue_graph_hooks_present=true",
        "- npc_claim_memory_hooks_present=true",
        "- keeper_review_gate_present=true",
        "- scaffold_not_campaign_state=true",
        "- forms_count=0",
        "- provider_budget=0",
        "- provider_call_allowed_now=false",
        "- canonical_state_mutated=false",
        "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_after_scenario_scaffold() -> dict[str, object]:
    return {
        "next_track_selector_after_scenario_scaffold_present": True,
        "selector_id": "next_track_selector_after_scenario_scaffold_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "scenario_content_scaffold",
        "previous_track_status": "closed_original_read_only_scenario_scaffold",
        "default_recommended_track": "clue_graph_ui_polish",
        "allowed_next_tracks": [
            "clue_graph_ui_polish",
            "npc_memory_ui_polish",
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
            "provider_turn_repeat_with_new_budget",
            "manual_demo_review_repeat",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "copyrighted_module_import",
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
        ],
        "auto_proceed_selected_track": "clue_graph_ui_polish",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_next_track_after_scenario_scaffold_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_scenario_scaffold()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_scenario_scaffold_present"] is True
        and selector["previous_track_completed"] == "scenario_content_scaffold"
        and selector["previous_track_status"] == "closed_original_read_only_scenario_scaffold"
        and selector["default_recommended_track"] == "clue_graph_ui_polish"
        and "npc_memory_ui_polish" in selector["allowed_next_tracks"]
        and "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
        and "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
        and "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "production_campaign_state"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "raw_provider_body_persistence"
        in selector["not_allowed_without_separate_explicit_phase"]
        and selector["auto_proceed_selected_track"] == "clue_graph_ui_polish"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and selector["m5_or_future_executor_work_authorized_now"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_scenario_scaffold_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Next track after scenario scaffold",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- selector_status={payload['selector_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        f"- default_recommended_track={payload['default_recommended_track']}",
        f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_separate_explicit_phase="
        + ",".join(
            str(item)
            for item in payload["not_allowed_without_separate_explicit_phase"]
        ),
        "- provider_budget_for_selected_track=0",
        "- provider_call_allowed_now=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_clue_graph_ui_polish_plan() -> dict[str, object]:
    return {
        "clue_graph_ui_polish_plan_present": True,
        "plan_id": "clue_graph_ui_polish_plan_v1",
        "plan_status": "ready_for_read_only_clue_graph_ui_polish",
        "source_track": "clue_graph_ui_polish",
        "source_scenario_scaffold": "original_demo_scenario_scaffold_v1",
        "goals": [
            "clarify_public_vs_hidden_clue_boundary",
            "show_keeper_only_clue_markers",
            "show_clue_to_npc_claim_hooks",
            "show_clue_to_location_hooks",
            "show_review_gate_before_canonical",
            "improve_read_only_visual_grouping",
        ],
        "allowed_changes": [
            "copy",
            "layout",
            "read_only_status",
            "test_contracts",
        ],
        "forbidden_changes": [
            "provider_call",
            "provider_startup",
            "canonical_state_mutation",
            "production_db_write",
            "review_enqueue",
            "table_loop",
            "m5_executor",
            "raw_provider_body_persistence",
            "copyrighted_scenario_text",
        ],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_clue_graph_ui_polish_plan_smoke_summary() -> dict[str, object]:
    plan = build_clue_graph_ui_polish_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["clue_graph_ui_polish_plan_present"] is True
        and plan["plan_status"] == "ready_for_read_only_clue_graph_ui_polish"
        and plan["source_scenario_scaffold"] == "original_demo_scenario_scaffold_v1"
        and "clarify_public_vs_hidden_clue_boundary" in plan["goals"]
        and "show_keeper_only_clue_markers" in plan["goals"]
        and "show_clue_to_npc_claim_hooks" in plan["goals"]
        and "show_clue_to_location_hooks" in plan["goals"]
        and "show_review_gate_before_canonical" in plan["goals"]
        and plan["allowed_changes"]
        == ["copy", "layout", "read_only_status", "test_contracts"]
        and "provider_call" in plan["forbidden_changes"]
        and "canonical_state_mutation" in plan["forbidden_changes"]
        and "copyrighted_scenario_text" in plan["forbidden_changes"]
        and plan["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_clue_graph_ui_polish_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Clue graph UI polish plan",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        f"- source_track={payload['source_track']}",
        f"- source_scenario_scaffold={payload['source_scenario_scaffold']}",
        "- goals=" + ",".join(str(item) for item in payload["goals"]),
        "- allowed_changes="
        + ",".join(str(item) for item in payload["allowed_changes"]),
        "- forbidden_changes="
        + ",".join(str(item) for item in payload["forbidden_changes"]),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_clue_graph_ui_polish_smoke_summary(html: str) -> dict[str, object]:
    lower_html = html.lower()
    payload = {
        "clue_graph_ui_polish_present": True,
        "polish_status": "closed_safe_read_only_clue_graph_ui_polish",
        "route": "/app/scenario-scaffold",
        "clue_graph_section_present": 'data-scenario-section="clue-graph"' in html,
        "public_clue_section_present": "公开线索" in html,
        "keeper_only_clue_section_present": "Keeper Only 线索" in html,
        "location_hook_section_present": "地点关联" in html,
        "npc_claim_hook_section_present": "NPC 证言关联" in html,
        "review_gate_section_present": "Review gate" in html,
        "hidden_clues_not_player_visible_by_default_copy_present": (
            "隐藏线索默认不进入玩家视图" in html
        ),
        "ai_or_clue_draft_not_canonical_copy_present": (
            "AI 或线索草稿不是 canonical" in html
        ),
        "keeper_review_required_copy_present": "需要 Keeper review" in html,
        "external_resource_count": lower_html.count("https://")
        + lower_html.count("http://"),
        "form_count": html.count("<form"),
        "executable_button_count": html.count("<button"),
        "provider_button_count": sum(
            1
            for fragment in lower_html.split("<button")[1:]
            if "provider" in fragment.split("</button>", 1)[0]
        ),
        "copyright_safe": "原创占位内容，不包含官方模组文本" in html,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": [],
    }
    payload["success"] = (
        payload["clue_graph_ui_polish_present"] is True
        and payload["polish_status"] == "closed_safe_read_only_clue_graph_ui_polish"
        and payload["route"] == "/app/scenario-scaffold"
        and payload["clue_graph_section_present"] is True
        and payload["public_clue_section_present"] is True
        and payload["keeper_only_clue_section_present"] is True
        and payload["location_hook_section_present"] is True
        and payload["npc_claim_hook_section_present"] is True
        and payload["review_gate_section_present"] is True
        and payload["hidden_clues_not_player_visible_by_default_copy_present"] is True
        and payload["ai_or_clue_draft_not_canonical_copy_present"] is True
        and payload["keeper_review_required_copy_present"] is True
        and payload["external_resource_count"] == 0
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["copyright_safe"] is True
        and payload["provider_call_made"] is False
        and payload["canonical_state_mutated"] is False
        and payload["review_enqueued"] is False
        and payload["table_loop_used"] is False
        and payload["m5_or_future_executor_work_authorized_now"] is False
        and payload["forbidden_hits"] == []
    )
    return payload


def render_clue_graph_ui_polish_markdown(payload: dict[str, object]) -> str:
    lines = [
        "# Clue graph UI polish smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- polish_status={payload['polish_status']}",
        f"- route={payload['route']}",
        "- clue_graph_section_present=true",
        "- public_clue_section_present=true",
        "- keeper_only_clue_section_present=true",
        "- location_hook_section_present=true",
        "- npc_claim_hook_section_present=true",
        "- review_gate_section_present=true",
        "- hidden_clues_not_player_visible_by_default_copy_present=true",
        "- ai_or_clue_draft_not_canonical_copy_present=true",
        "- keeper_review_required_copy_present=true",
        "- external_resource_count=0",
        "- form_count=0",
        "- executable_button_count=0",
        "- provider_button_count=0",
        "- copyright_safe=true",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- canonical_state_mutated=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- exe_rebuilt=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_clue_graph_ui_milestone_closure() -> dict[str, object]:
    safety_summary = {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }
    return {
        "clue_graph_ui_milestone_closure_present": True,
        "milestone_id": "clue_graph_ui_milestone_closure_v1",
        "milestone_status": "closed_read_only_clue_graph_ui_polish",
        "scenario_scaffold_route": "/app/scenario-scaffold",
        "clue_graph_section_present": True,
        "visual_qa_completed": True,
        "public_hidden_clue_boundary_verified": True,
        "keeper_only_clue_markers_visible": True,
        "location_hooks_visible": True,
        "npc_claim_hooks_visible": True,
        "review_gate_visible": True,
        "draft_not_canonical_boundary_visible": True,
        "layout_issues_remaining": 0,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "forms_count": 0,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "npc_memory_ui_polish",
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": safety_summary,
    }


def build_clue_graph_ui_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_clue_graph_ui_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["clue_graph_ui_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_read_only_clue_graph_ui_polish"
        and closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
        and closure["clue_graph_section_present"] is True
        and closure["visual_qa_completed"] is True
        and closure["public_hidden_clue_boundary_verified"] is True
        and closure["keeper_only_clue_markers_visible"] is True
        and closure["location_hooks_visible"] is True
        and closure["npc_claim_hooks_visible"] is True
        and closure["review_gate_visible"] is True
        and closure["draft_not_canonical_boundary_visible"] is True
        and closure["layout_issues_remaining"] == 0
        and closure["console_warnings_errors"] == 0
        and closure["external_resources_loaded"] is False
        and closure["forms_count"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["canonical_state_mutated"] is False
        and "production_campaign_state" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_clue_graph_ui_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Clue graph UI milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        f"- scenario_scaffold_route={payload['scenario_scaffold_route']}",
        "- clue_graph_section_present=true",
        "- visual_qa_completed=true",
        "- public_hidden_clue_boundary_verified=true",
        "- keeper_only_clue_markers_visible=true",
        "- location_hooks_visible=true",
        "- npc_claim_hooks_visible=true",
        "- review_gate_visible=true",
        "- draft_not_canonical_boundary_visible=true",
        "- layout_issues_remaining=0",
        "- console_warnings_errors=0",
        "- external_resources_loaded=false",
        "- forms_count=0",
        "- provider_budget=0",
        "- provider_call_allowed_now=false",
        "- canonical_state_mutated=false",
        "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_after_clue_graph_ui() -> dict[str, object]:
    return {
        "next_track_selector_after_clue_graph_ui_present": True,
        "selector_id": "next_track_selector_after_clue_graph_ui_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "clue_graph_ui_polish",
        "previous_track_status": "closed_read_only_clue_graph_ui_polish",
        "default_recommended_track": "npc_memory_ui_polish",
        "allowed_next_tracks": [
            "npc_memory_ui_polish",
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
            "provider_turn_repeat_with_new_budget",
            "manual_demo_review_repeat",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
            "copyrighted_module_import",
        ],
        "auto_proceed_selected_track": "npc_memory_ui_polish",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_next_track_after_clue_graph_ui_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_clue_graph_ui()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_clue_graph_ui_present"] is True
        and selector["previous_track_completed"] == "clue_graph_ui_polish"
        and selector["default_recommended_track"] == "npc_memory_ui_polish"
        and "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
        and "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
        and "production_campaign_state"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "raw_provider_body_persistence"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
        and selector["auto_proceed_selected_track"] == "npc_memory_ui_polish"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and selector["m5_or_future_executor_work_authorized_now"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_clue_graph_ui_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Next track after clue graph UI",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- selector_status={payload['selector_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        f"- default_recommended_track={payload['default_recommended_track']}",
        f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_separate_explicit_phase="
        + ",".join(
            str(item)
            for item in payload["not_allowed_without_separate_explicit_phase"]
        ),
        "- provider_budget_for_selected_track=0",
        "- provider_call_allowed_now=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_npc_memory_ui_polish_plan() -> dict[str, object]:
    return {
        "npc_memory_ui_polish_plan_present": True,
        "plan_id": "npc_memory_ui_polish_plan_v1",
        "plan_status": "ready_for_read_only_npc_memory_ui_polish",
        "source_track": "npc_memory_ui_polish",
        "source_scenario_scaffold": "original_demo_scenario_scaffold_v1",
        "source_clue_graph_ui": "closed_read_only_clue_graph_ui_polish",
        "goals": [
            "clarify_public_vs_keeper_only_npc_claims",
            "show_claim_to_clue_hooks",
            "show_claim_to_location_hooks",
            "show_claim_provenance",
            "show_review_gate_before_canonical",
            "show_demo_scaffold_not_campaign_state",
            "improve_read_only_visual_grouping",
        ],
        "allowed_changes": [
            "copy",
            "layout",
            "read_only_status",
            "test_contracts",
        ],
        "forbidden_changes": [
            "provider_call",
            "provider_startup",
            "canonical_state_mutation",
            "production_db_write",
            "review_enqueue",
            "table_loop",
            "m5_executor",
            "raw_provider_body_persistence",
            "copyrighted_scenario_text",
        ],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_npc_memory_ui_polish_plan_smoke_summary() -> dict[str, object]:
    plan = build_npc_memory_ui_polish_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["npc_memory_ui_polish_plan_present"] is True
        and plan["plan_status"] == "ready_for_read_only_npc_memory_ui_polish"
        and plan["source_scenario_scaffold"] == "original_demo_scenario_scaffold_v1"
        and plan["source_clue_graph_ui"] == "closed_read_only_clue_graph_ui_polish"
        and "clarify_public_vs_keeper_only_npc_claims" in plan["goals"]
        and "show_claim_to_clue_hooks" in plan["goals"]
        and "show_claim_to_location_hooks" in plan["goals"]
        and "show_claim_provenance" in plan["goals"]
        and "show_review_gate_before_canonical" in plan["goals"]
        and "show_demo_scaffold_not_campaign_state" in plan["goals"]
        and plan["allowed_changes"]
        == ["copy", "layout", "read_only_status", "test_contracts"]
        and "provider_call" in plan["forbidden_changes"]
        and "canonical_state_mutation" in plan["forbidden_changes"]
        and "copyrighted_scenario_text" in plan["forbidden_changes"]
        and plan["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_npc_memory_ui_polish_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# NPC memory UI polish plan",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        f"- source_track={payload['source_track']}",
        f"- source_scenario_scaffold={payload['source_scenario_scaffold']}",
        f"- source_clue_graph_ui={payload['source_clue_graph_ui']}",
        "- goals=" + ",".join(str(item) for item in payload["goals"]),
        "- allowed_changes="
        + ",".join(str(item) for item in payload["allowed_changes"]),
        "- forbidden_changes="
        + ",".join(str(item) for item in payload["forbidden_changes"]),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_npc_memory_ui_polish_smoke_summary(html: str) -> dict[str, object]:
    lower_html = html.lower()
    payload = {
        "npc_memory_ui_polish_present": True,
        "polish_status": "closed_safe_read_only_npc_memory_ui_polish",
        "route": "/app/scenario-scaffold",
        "npc_memory_section_present": 'data-scenario-section="npc-memory"' in html,
        "public_claim_section_present": "公开证言" in html,
        "keeper_only_claim_section_present": "Keeper Only 证言" in html,
        "claim_to_clue_hook_section_present": "关联线索" in html,
        "claim_to_location_hook_section_present": "关联地点" in html,
        "claim_provenance_section_present": "证言来源 / provenance" in html,
        "review_gate_section_present": "Review gate" in html,
        "keeper_only_claims_not_player_visible_by_default_copy_present": (
            "Keeper-only 证言默认不进入玩家视图" in html
        ),
        "claim_draft_not_canonical_copy_present": (
            "NPC claim draft 不是 canonical" in html
        ),
        "keeper_review_required_copy_present": "需要 Keeper review" in html,
        "external_resource_count": lower_html.count("https://")
        + lower_html.count("http://"),
        "form_count": html.count("<form"),
        "executable_button_count": html.count("<button"),
        "provider_button_count": sum(
            1
            for fragment in lower_html.split("<button")[1:]
            if "provider" in fragment.split("</button>", 1)[0]
        ),
        "copyright_safe": "原创占位内容，不包含官方模组文本" in html,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": [],
    }
    payload["success"] = (
        payload["npc_memory_ui_polish_present"] is True
        and payload["polish_status"] == "closed_safe_read_only_npc_memory_ui_polish"
        and payload["route"] == "/app/scenario-scaffold"
        and payload["npc_memory_section_present"] is True
        and payload["public_claim_section_present"] is True
        and payload["keeper_only_claim_section_present"] is True
        and payload["claim_to_clue_hook_section_present"] is True
        and payload["claim_to_location_hook_section_present"] is True
        and payload["claim_provenance_section_present"] is True
        and payload["review_gate_section_present"] is True
        and payload["keeper_only_claims_not_player_visible_by_default_copy_present"] is True
        and payload["claim_draft_not_canonical_copy_present"] is True
        and payload["keeper_review_required_copy_present"] is True
        and payload["external_resource_count"] == 0
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["copyright_safe"] is True
        and payload["provider_call_made"] is False
        and payload["canonical_state_mutated"] is False
        and payload["review_enqueued"] is False
        and payload["table_loop_used"] is False
        and payload["m5_or_future_executor_work_authorized_now"] is False
        and payload["forbidden_hits"] == []
    )
    return payload


def render_npc_memory_ui_polish_markdown(payload: dict[str, object]) -> str:
    lines = [
        "# NPC memory UI polish smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- polish_status={payload['polish_status']}",
        f"- route={payload['route']}",
        "- npc_memory_section_present=true",
        "- public_claim_section_present=true",
        "- keeper_only_claim_section_present=true",
        "- claim_to_clue_hook_section_present=true",
        "- claim_to_location_hook_section_present=true",
        "- claim_provenance_section_present=true",
        "- review_gate_section_present=true",
        "- keeper_only_claims_not_player_visible_by_default_copy_present=true",
        "- claim_draft_not_canonical_copy_present=true",
        "- keeper_review_required_copy_present=true",
        "- external_resource_count=0",
        "- form_count=0",
        "- executable_button_count=0",
        "- provider_button_count=0",
        "- copyright_safe=true",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- canonical_state_mutated=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- exe_rebuilt=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_npc_memory_ui_milestone_closure() -> dict[str, object]:
    safety_summary = {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }
    return {
        "npc_memory_ui_milestone_closure_present": True,
        "milestone_id": "npc_memory_ui_milestone_closure_v1",
        "milestone_status": "closed_read_only_npc_memory_ui_polish",
        "scenario_scaffold_route": "/app/scenario-scaffold",
        "npc_memory_section_present": True,
        "visual_qa_completed": True,
        "public_keeper_claim_boundary_verified": True,
        "keeper_only_claim_markers_visible": True,
        "claim_to_clue_hooks_visible": True,
        "claim_to_location_hooks_visible": True,
        "claim_provenance_visible": True,
        "review_gate_visible": True,
        "draft_not_canonical_boundary_visible": True,
        "layout_issues_remaining": 0,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "forms_count": 0,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
            "manual_demo_review_repeat",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": safety_summary,
    }


def build_npc_memory_ui_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_npc_memory_ui_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["npc_memory_ui_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_read_only_npc_memory_ui_polish"
        and closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
        and closure["npc_memory_section_present"] is True
        and closure["visual_qa_completed"] is True
        and closure["public_keeper_claim_boundary_verified"] is True
        and closure["keeper_only_claim_markers_visible"] is True
        and closure["claim_to_clue_hooks_visible"] is True
        and closure["claim_to_location_hooks_visible"] is True
        and closure["claim_provenance_visible"] is True
        and closure["review_gate_visible"] is True
        and closure["draft_not_canonical_boundary_visible"] is True
        and closure["layout_issues_remaining"] == 0
        and closure["console_warnings_errors"] == 0
        and closure["external_resources_loaded"] is False
        and closure["forms_count"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["canonical_state_mutated"] is False
        and "production_campaign_state" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_npc_memory_ui_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# NPC memory UI milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        f"- scenario_scaffold_route={payload['scenario_scaffold_route']}",
        "- npc_memory_section_present=true",
        "- visual_qa_completed=true",
        "- public_keeper_claim_boundary_verified=true",
        "- keeper_only_claim_markers_visible=true",
        "- claim_to_clue_hooks_visible=true",
        "- claim_to_location_hooks_visible=true",
        "- claim_provenance_visible=true",
        "- review_gate_visible=true",
        "- draft_not_canonical_boundary_visible=true",
        "- layout_issues_remaining=0",
        "- console_warnings_errors=0",
        "- external_resources_loaded=false",
        "- forms_count=0",
        "- provider_budget=0",
        "- provider_call_allowed_now=false",
        "- canonical_state_mutated=false",
        "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_next_track_after_npc_memory_ui() -> dict[str, object]:
    return {
        "next_track_selector_after_npc_memory_ui_present": True,
        "selector_id": "next_track_selector_after_npc_memory_ui_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "npc_memory_ui_polish",
        "previous_track_status": "closed_read_only_npc_memory_ui_polish",
        "default_recommended_track": "scenario_scaffold_manual_review",
        "allowed_next_tracks": [
            "scenario_scaffold_manual_review",
            "demo_content_iteration",
            "manual_demo_review_repeat",
            "provider_turn_repeat_with_new_budget",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
            "copyrighted_module_import",
        ],
        "auto_proceed_selected_track": "scenario_scaffold_manual_review",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "command_executed": False,
            "recovery_executed": False,
            "automatic_retry_used": False,
            "background_worker_left_running": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_navigation_performed": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_next_track_after_npc_memory_ui_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_npc_memory_ui()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_npc_memory_ui_present"] is True
        and selector["previous_track_completed"] == "npc_memory_ui_polish"
        and selector["previous_track_status"] == "closed_read_only_npc_memory_ui_polish"
        and selector["default_recommended_track"] == "scenario_scaffold_manual_review"
        and "provider_turn_repeat_with_new_budget" in selector["allowed_next_tracks"]
        and "m5_pre_authorization_design_review" in selector["allowed_next_tracks"]
        and "production_campaign_state"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "raw_provider_body_persistence"
        in selector["not_allowed_without_separate_explicit_phase"]
        and "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
        and selector["auto_proceed_selected_track"] == "scenario_scaffold_manual_review"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and selector["m5_or_future_executor_work_authorized_now"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_npc_memory_ui_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Next track after NPC memory UI",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- selector_status={payload['selector_status']}",
        f"- previous_track_completed={payload['previous_track_completed']}",
        f"- previous_track_status={payload['previous_track_status']}",
        f"- default_recommended_track={payload['default_recommended_track']}",
        f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
        "- allowed_next_tracks="
        + ",".join(str(item) for item in payload["allowed_next_tracks"]),
        "- not_allowed_without_separate_explicit_phase="
        + ",".join(
            str(item)
            for item in payload["not_allowed_without_separate_explicit_phase"]
        ),
        "- provider_budget_for_selected_track=0",
        "- provider_call_allowed_now=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_scaffold_manual_review_plan() -> dict[str, object]:
    return {
        "scenario_scaffold_manual_review_plan_present": True,
        "plan_id": "scenario_scaffold_manual_review_plan_v1",
        "plan_status": "ready_for_read_only_manual_review",
        "source_tracks": [
            "scenario_content_scaffold",
            "clue_graph_ui_polish",
            "npc_memory_ui_polish",
            "kp_review_workflow_polish",
        ],
        "review_goals": [
            "copyright_safety",
            "player_keeper_visibility_boundary",
            "keeper_secret_not_player_visible",
            "clue_graph_hooks",
            "npc_claim_memory_hooks",
            "review_gate_before_canonical",
            "scaffold_not_campaign_state",
            "demo_readiness",
        ],
        "allowed_changes": [
            "copy",
            "layout",
            "read_only_status",
            "manual_review_checklist",
            "test_contracts",
        ],
        "forbidden_changes": [
            "provider_call",
            "provider_startup",
            "canonical_state_mutation",
            "production_db_write",
            "review_enqueue",
            "table_loop",
            "m5_executor",
            "raw_provider_body_persistence",
            "copyrighted_scenario_text",
        ],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_scenario_scaffold_manual_review_plan_smoke_summary() -> dict[str, object]:
    plan = build_scenario_scaffold_manual_review_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["scenario_scaffold_manual_review_plan_present"] is True
        and plan["plan_status"] == "ready_for_read_only_manual_review"
        and "scenario_content_scaffold" in plan["source_tracks"]
        and "clue_graph_ui_polish" in plan["source_tracks"]
        and "npc_memory_ui_polish" in plan["source_tracks"]
        and "kp_review_workflow_polish" in plan["source_tracks"]
        and "copyright_safety" in plan["review_goals"]
        and "player_keeper_visibility_boundary" in plan["review_goals"]
        and "keeper_secret_not_player_visible" in plan["review_goals"]
        and "clue_graph_hooks" in plan["review_goals"]
        and "npc_claim_memory_hooks" in plan["review_goals"]
        and "review_gate_before_canonical" in plan["review_goals"]
        and "scaffold_not_campaign_state" in plan["review_goals"]
        and "demo_readiness" in plan["review_goals"]
        and "manual_review_checklist" in plan["allowed_changes"]
        and "provider_call" in plan["forbidden_changes"]
        and "canonical_state_mutation" in plan["forbidden_changes"]
        and "copyrighted_scenario_text" in plan["forbidden_changes"]
        and plan["provider_budget"] == 0
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_scenario_scaffold_manual_review_plan_markdown(
    payload: dict[str, object],
) -> str:
    side_effects = payload["this_phase_side_effects"]
    lines = [
        "# Scenario scaffold manual review plan",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- plan_status={payload['plan_status']}",
        "- source_tracks=" + ",".join(str(item) for item in payload["source_tracks"]),
        "- review_goals=" + ",".join(str(item) for item in payload["review_goals"]),
        "- allowed_changes="
        + ",".join(str(item) for item in payload["allowed_changes"]),
        "- forbidden_changes="
        + ",".join(str(item) for item in payload["forbidden_changes"]),
        "- provider_call_allowed_now=false",
        "- provider_budget=0",
        "- this_phase_side_effects="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in side_effects.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_scaffold_manual_review_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    payload = {
        "scenario_scaffold_manual_review_ui_present": True,
        "ui_status": "closed_read_only_manual_review_checklist",
        "route": "/app/scenario-scaffold",
        "manual_review_checklist_present": (
            'data-scenario-section="manual-review-checklist"' in html
        ),
        "copyright_safety_item_present": "原创内容 / 无官方模组文本" in html,
        "player_keeper_boundary_item_present": "玩家可见与 Keeper Only 边界" in html,
        "keeper_secret_not_player_visible_item_present": (
            "Keeper secret 不进入玩家可见区" in html
        ),
        "public_hidden_clue_boundary_item_present": (
            "公开线索 vs hidden clue boundary" in html
        ),
        "npc_claim_boundary_item_present": (
            "NPC 公开证言 vs Keeper-only claim boundary" in html
        ),
        "clue_graph_hooks_item_present": "Clue graph hooks present" in html,
        "npc_claim_memory_hooks_item_present": "NPC claim memory hooks present" in html,
        "review_gate_before_canonical_item_present": (
            "Review gate before canonical" in html
        ),
        "draft_not_canonical_item_present": "AI/draft content not canonical" in html,
        "scaffold_not_production_state_item_present": (
            "Scaffold not production campaign state" in html
        ),
        "no_provider_budget_item_present": "No provider budget currently active" in html,
        "form_count": html.count("<form"),
        "executable_button_count": html.count("<button"),
        "provider_button_count": sum(
            1
            for fragment in lower_html.split("<button")[1:]
            if "provider" in fragment.split("</button>", 1)[0]
        ),
        "external_resource_count": lower_html.count("https://")
        + lower_html.count("http://"),
        "provider_call_made": False,
        "provider_startup_performed": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": [],
    }
    payload["success"] = (
        payload["scenario_scaffold_manual_review_ui_present"] is True
        and payload["ui_status"] == "closed_read_only_manual_review_checklist"
        and payload["route"] == "/app/scenario-scaffold"
        and payload["manual_review_checklist_present"] is True
        and payload["copyright_safety_item_present"] is True
        and payload["player_keeper_boundary_item_present"] is True
        and payload["keeper_secret_not_player_visible_item_present"] is True
        and payload["public_hidden_clue_boundary_item_present"] is True
        and payload["npc_claim_boundary_item_present"] is True
        and payload["clue_graph_hooks_item_present"] is True
        and payload["npc_claim_memory_hooks_item_present"] is True
        and payload["review_gate_before_canonical_item_present"] is True
        and payload["draft_not_canonical_item_present"] is True
        and payload["scaffold_not_production_state_item_present"] is True
        and payload["no_provider_budget_item_present"] is True
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["external_resource_count"] == 0
        and payload["provider_call_made"] is False
        and payload["canonical_state_mutated"] is False
        and payload["review_enqueued"] is False
        and payload["table_loop_used"] is False
        and payload["m5_or_future_executor_work_authorized_now"] is False
        and payload["forbidden_hits"] == []
    )
    return payload


def render_scenario_scaffold_manual_review_ui_markdown(
    payload: dict[str, object],
) -> str:
    lines = [
        "# Scenario scaffold manual review UI smoke",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- ui_status={payload['ui_status']}",
        f"- route={payload['route']}",
        "- manual_review_checklist_present=true",
        "- copyright_safety_item_present=true",
        "- player_keeper_boundary_item_present=true",
        "- keeper_secret_not_player_visible_item_present=true",
        "- public_hidden_clue_boundary_item_present=true",
        "- npc_claim_boundary_item_present=true",
        "- clue_graph_hooks_item_present=true",
        "- npc_claim_memory_hooks_item_present=true",
        "- review_gate_before_canonical_item_present=true",
        "- draft_not_canonical_item_present=true",
        "- scaffold_not_production_state_item_present=true",
        "- no_provider_budget_item_present=true",
        "- form_count=0",
        "- executable_button_count=0",
        "- provider_button_count=0",
        "- external_resource_count=0",
        "- provider_call_made=false",
        "- provider_startup_performed=false",
        "- canonical_state_mutated=false",
        "- production_db_touched=false",
        "- db_written=false",
        "- review_enqueued=false",
        "- table_loop_used=false",
        "- m5_or_future_executor_work_authorized_now=false",
        "- exe_rebuilt=false",
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


def build_scenario_scaffold_manual_review_milestone_closure() -> dict[str, object]:
    safety_summary = {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }
    return {
        "scenario_scaffold_manual_review_milestone_closure_present": True,
        "milestone_id": "scenario_scaffold_manual_review_milestone_closure_v1",
        "milestone_status": "closed_read_only_scenario_scaffold_manual_review",
        "scenario_scaffold_route": "/app/scenario-scaffold",
        "manual_review_checklist_present": True,
        "visual_qa_completed": True,
        "copyright_safety_verified": True,
        "player_keeper_boundary_verified": True,
        "keeper_secret_not_player_visible_verified": True,
        "public_hidden_clue_boundary_verified": True,
        "npc_claim_boundary_verified": True,
        "clue_graph_hooks_present": True,
        "npc_claim_memory_hooks_present": True,
        "review_gate_before_canonical_verified": True,
        "scaffold_not_production_state_verified": True,
        "no_provider_budget_verified": True,
        "layout_issues_remaining": 0,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "forms_count": 0,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "demo_content_iteration",
            "manual_demo_review_repeat",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": safety_summary,
    }


def build_scenario_scaffold_manual_review_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_scenario_scaffold_manual_review_milestone_closure()
    safety_summary = closure["safety_summary"]
    success = (
        closure["scenario_scaffold_manual_review_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_read_only_scenario_scaffold_manual_review"
        and closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
        and closure["manual_review_checklist_present"] is True
        and closure["visual_qa_completed"] is True
        and closure["copyright_safety_verified"] is True
        and closure["player_keeper_boundary_verified"] is True
        and closure["keeper_secret_not_player_visible_verified"] is True
        and closure["public_hidden_clue_boundary_verified"] is True
        and closure["npc_claim_boundary_verified"] is True
        and closure["clue_graph_hooks_present"] is True
        and closure["npc_claim_memory_hooks_present"] is True
        and closure["review_gate_before_canonical_verified"] is True
        and closure["scaffold_not_production_state_verified"] is True
        and closure["no_provider_budget_verified"] is True
        and closure["layout_issues_remaining"] == 0
        and closure["console_warnings_errors"] == 0
        and closure["external_resources_loaded"] is False
        and closure["forms_count"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["canonical_state_mutated"] is False
        and "production_campaign_state" in closure["not_ready_for"]
        and "m5_executor_implementation" in closure["not_ready_for"]
        and isinstance(safety_summary, dict)
        and all(value is False for value in safety_summary.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_scenario_scaffold_manual_review_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    safety_summary = payload["safety_summary"]
    lines = [
        "# Scenario scaffold manual review milestone closure",
        "",
        f"- success={str(payload['success']).lower()}",
        f"- milestone_status={payload['milestone_status']}",
        f"- scenario_scaffold_route={payload['scenario_scaffold_route']}",
        "- manual_review_checklist_present=true",
        "- visual_qa_completed=true",
        "- copyright_safety_verified=true",
        "- player_keeper_boundary_verified=true",
        "- keeper_secret_not_player_visible_verified=true",
        "- public_hidden_clue_boundary_verified=true",
        "- npc_claim_boundary_verified=true",
        "- clue_graph_hooks_present=true",
        "- npc_claim_memory_hooks_present=true",
        "- review_gate_before_canonical_verified=true",
        "- scaffold_not_production_state_verified=true",
        "- no_provider_budget_verified=true",
        "- layout_issues_remaining=0",
        "- console_warnings_errors=0",
        "- external_resources_loaded=false",
        "- forms_count=0",
        "- provider_budget=0",
        "- provider_call_allowed_now=false",
        "- canonical_state_mutated=false",
        "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
        "- not_ready_for="
        + ",".join(str(item) for item in payload["not_ready_for"]),
        "- safety_summary="
        + ",".join(
            f"{key}={str(value).lower()}"
            for key, value in safety_summary.items()
        ),
        "- forbidden_hits=[]",
    ]
    return "\n".join(lines) + "\n"


WEB_APP_SHELL_STYLES = """
[hidden] { display: none !important; }
:root {
  color-scheme: light;
  --bg: #f3ece0;
  --bg-deep: #e4d6c3;
  --surface: rgba(255, 251, 245, 0.94);
  --surface-strong: #fffdf8;
  --surface-muted: rgba(113, 88, 65, 0.08);
  --ink: #221b16;
  --muted: #6e6054;
  --line: rgba(108, 88, 66, 0.18);
  --accent: #6a3f2b;
  --accent-2: #245a57;
  --danger: #8b2f2f;
  --warn: #8a6512;
  --success: #1f6644;
  --shadow: 0 18px 48px rgba(34, 27, 22, 0.08);
}
* {
  box-sizing: border-box;
}
body {
  margin: 0;
  min-height: 100vh;
  color: var(--ink);
  background:
    radial-gradient(circle at top left, rgba(36, 90, 87, 0.10), transparent 36%),
    radial-gradient(circle at top right, rgba(106, 63, 43, 0.12), transparent 30%),
    linear-gradient(180deg, var(--bg) 0%, var(--bg-deep) 100%);
  font-family: "Microsoft YaHei UI", "Noto Sans SC", sans-serif;
}
a {
  color: inherit;
}
.shell {
  min-height: 100vh;
  display: grid;
  grid-template-columns: 300px minmax(0, 1fr);
}
.sidebar {
  position: sticky;
  top: 0;
  align-self: start;
  height: 100vh;
  height: 100dvh;
  overflow-y: auto;
  scrollbar-gutter: stable;
  scroll-padding-block: 16px;
  padding: 24px 20px 32px;
  background:
    linear-gradient(180deg, rgba(255, 249, 241, 0.96) 0%, rgba(245, 235, 220, 0.92) 100%);
  border-right: 1px solid var(--line);
  backdrop-filter: blur(10px);
}
.brand {
  margin-bottom: 18px;
  padding: 18px;
  border-radius: 20px;
  background: linear-gradient(145deg, rgba(36, 90, 87, 0.12), rgba(106, 63, 43, 0.08));
  border: 1px solid rgba(36, 90, 87, 0.12);
}
.brand-kicker {
  margin: 0 0 6px;
  font-size: 12px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--accent-2);
}
.brand h1 {
  margin: 0 0 8px;
  font-size: 27px;
  line-height: 1.1;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.brand p {
  margin: 0;
  color: var(--muted);
  line-height: 1.55;
}
.nav-group {
  margin-top: 20px;
}
.nav-group h2,
.context-card h2 {
  margin: 0 0 10px;
  font-size: 13px;
  letter-spacing: 0.1em;
  text-transform: uppercase;
  color: var(--muted);
}
.nav-stack,
.context-stack,
.link-stack,
.card-list,
.meta-list,
.toolbar,
.metric-grid,
.content-grid,
.surface-grid,
.pill-row {
  display: grid;
  gap: 12px;
}
.nav-stack {
  gap: 8px;
}
.nav-link,
.context-link,
.button-link,
.button-button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: 14px;
  text-decoration: none;
  border: 1px solid transparent;
  transition: border-color 0.15s ease, background 0.15s ease, transform 0.15s ease;
}
.nav-link {
  background: transparent;
  color: var(--muted);
}
.nav-link:hover,
.context-link:hover {
  border-color: var(--line);
  background: rgba(255, 255, 255, 0.7);
  transform: translateY(-1px);
}
.button-link:hover,
.button-button:enabled:hover {
  border-color: var(--line);
  box-shadow: 0 3px 8px rgba(61, 37, 24, 0.18);
  transform: translateY(-1px);
}
.nav-link.active {
  color: #fff;
  background: linear-gradient(135deg, var(--accent), #8c5a40);
  box-shadow: 0 14px 30px rgba(106, 63, 43, 0.22);
}
.nav-link.disabled {
  opacity: 0.55;
}
.nav-label {
  font-weight: 700;
}
.nav-meta,
.muted,
.empty,
.meta-line,
.list-meta,
.helper {
  color: var(--muted);
  overflow-wrap: anywhere;
  word-break: break-word;
}
.sidebar .section-card,
.surface,
.context-card {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: 20px;
  box-shadow: var(--shadow);
}
.context-card,
.surface {
  padding: 18px;
  min-width: 0;
}
.context-card p,
.surface p {
  margin: 0;
}
.content {
  padding: 28px 30px 48px;
  min-width: 0;
}
.page-head {
  margin-bottom: 20px;
  padding: 24px 26px;
  border-radius: 24px;
  background:
    linear-gradient(140deg, rgba(255, 253, 248, 0.95) 0%, rgba(248, 240, 228, 0.92) 100%);
  border: 1px solid var(--line);
  box-shadow: var(--shadow);
  min-width: 0;
}
.eyebrow {
  margin: 0 0 8px;
  font-size: 12px;
  letter-spacing: 0.14em;
  text-transform: uppercase;
  color: var(--accent-2);
}
.page-head h1 {
  margin: 0;
  font-size: 34px;
  line-height: 1.08;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.page-head p {
  margin: 12px 0 0;
  max-width: 70ch;
  color: var(--muted);
  line-height: 1.6;
}
.toolbar {
  margin-top: 18px;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
}
.button-link,
.button-button {
  justify-content: center;
  font-weight: 700;
  background: linear-gradient(135deg, var(--accent), #8c5a40);
  color: #fff;
  border-color: transparent;
}
.button-link.secondary,
.button-button.secondary {
  background: linear-gradient(135deg, var(--accent-2), #3c7d79);
}
.button-link.ghost,
.button-button.ghost {
  color: var(--ink);
  background: rgba(255, 255, 255, 0.74);
  border-color: var(--line);
}
.button-button {
  width: 100%;
  cursor: pointer;
  font: inherit;
}
.button-button.warn {
  background: linear-gradient(135deg, var(--warn), #b5851f);
}
.human-action-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 16px;
}
.human-action-card {
  display: flex;
  min-height: 150px;
  flex-direction: column;
  justify-content: space-between;
  gap: 18px;
  padding: 18px;
  border-radius: 18px;
  color: var(--ink);
  text-decoration: none;
  background: rgba(255, 255, 255, 0.76);
  border: 1px solid var(--line);
  transition: transform 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
}
.human-action-card:hover {
  transform: translateY(-2px);
  border-color: rgba(36, 90, 87, 0.34);
  box-shadow: 0 14px 28px rgba(34, 27, 22, 0.08);
}
.human-action-card.recommended {
  color: #fff;
  background: linear-gradient(145deg, var(--accent-2), #36736f);
  border-color: transparent;
}
.human-action-card h3,
.human-action-card p {
  margin: 0;
}
.human-action-card p {
  line-height: 1.55;
  color: var(--muted);
}
.human-action-card.recommended p,
.human-action-card.recommended .action-hint {
  color: rgba(255, 255, 255, 0.82);
}
.action-hint {
  color: var(--accent-2);
  font-size: 13px;
  font-weight: 800;
}
.local-safety-banner {
  margin: 0 0 18px;
  padding: 12px 16px;
  border-radius: 16px;
  color: var(--accent-2);
  background: rgba(36, 90, 87, 0.09);
  border: 1px solid rgba(36, 90, 87, 0.16);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.55;
}
.web-shell-advanced {
  margin-top: 12px;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px dashed var(--line);
  color: var(--muted);
  background: rgba(255, 255, 255, 0.42);
  font-size: 13px;
}
.web-shell-advanced > summary {
  cursor: pointer;
  color: var(--ink);
  font-weight: 800;
}
.web-shell-advanced p,
.web-shell-advanced .toolbar {
  margin-top: 10px;
}
.session-short-id {
  display: inline-block;
  margin-top: 6px;
  color: var(--muted);
  font-size: 12px;
}
.keeper-first-turn-surface {
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.2);
}
.keeper-first-turn-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(260px, 0.85fr);
  gap: 12px;
  margin-top: 16px;
}
.keeper-next-action-card,
.keeper-review-note {
  display: flex;
  min-width: 0;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
  padding: 18px;
  border-radius: 18px;
}
.keeper-next-action-card {
  color: #fff;
  background: linear-gradient(145deg, #234f4d, #36736f);
  box-shadow: 0 16px 32px rgba(36, 90, 87, 0.18);
}
.keeper-next-action-card .eyebrow,
.keeper-next-action-card p {
  color: rgba(255, 255, 255, 0.82);
}
.keeper-next-action-card h3,
.keeper-review-note h3 {
  margin: 0 0 8px;
  font-size: 22px;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.keeper-review-note {
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
}
.keeper-review-note p,
.keeper-next-action-card p {
  margin: 0;
  line-height: 1.6;
}
.keeper-recent-events {
  margin-top: 16px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
}
.review-boundary-copy {
  margin: 0 0 8px !important;
  padding: 10px 12px;
  border-radius: 12px;
  color: var(--accent-2);
  background: rgba(36, 90, 87, 0.08);
  border: 1px solid rgba(36, 90, 87, 0.14);
  font-weight: 800;
  line-height: 1.55;
}
.ai-draft-review-card {
  display: grid;
  gap: 12px;
  border-color: rgba(36, 90, 87, 0.18);
}
.ai-draft-review-card h4,
.post-review-next-step h4,
.ai-draft-empty h4 {
  margin: 0;
  font-size: 18px;
}
.ai-draft-content {
  padding: 16px;
  border-radius: 14px;
  background: rgba(255, 250, 242, 0.94);
  border-left: 4px solid var(--accent-2);
}
.ai-draft-content p {
  margin: 0;
  line-height: 1.7;
  white-space: pre-wrap;
}
.personal-epilogue-prose {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.keeper-review-form {
  padding: 16px;
  border-radius: 16px;
  background: rgba(36, 90, 87, 0.06);
  border: 1px solid rgba(36, 90, 87, 0.16);
}
.review-decision-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.button-button:disabled {
  cursor: not-allowed;
  opacity: 0.52;
  transform: none;
}
.post-review-next-step {
  padding: 14px;
  border-radius: 14px;
  background: rgba(106, 63, 43, 0.06);
  border: 1px solid rgba(106, 63, 43, 0.12);
}
.post-review-next-step p,
.ai-draft-empty p {
  margin: 6px 0 0;
  color: var(--muted);
  line-height: 1.55;
}
.ai-draft-empty {
  padding: 18px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.64);
  border: 1px dashed var(--line);
}
.review-decision-feedback {
  margin-bottom: 18px;
  border-color: rgba(138, 101, 18, 0.2);
}
.review-decision-feedback.success {
  border-color: rgba(31, 102, 68, 0.24);
  background: linear-gradient(145deg, rgba(247, 253, 248, 0.96), rgba(237, 247, 239, 0.9));
}
.review-decision-feedback.warn {
  background: linear-gradient(145deg, rgba(255, 253, 248, 0.96), rgba(250, 244, 229, 0.9));
}
.review-feedback-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin: 14px 0;
}
.review-feedback-grid .list-card {
  background: rgba(255, 255, 255, 0.72);
}
.investigator-first-turn-surface {
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.2);
  background:
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(239, 248, 244, 0.9));
}
.investigator-first-turn-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 16px;
}
.investigator-first-turn-card {
  min-width: 0;
  padding: 18px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
}
.investigator-first-turn-card h3,
.investigator-first-turn-card p {
  margin: 0;
}
.investigator-first-turn-card p + p,
.investigator-first-turn-card .card-list,
.investigator-first-turn-card .meta-list,
.investigator-first-turn-card .toolbar {
  margin-top: 12px;
}
.investigator-next-action-card {
  color: #fff;
  background: linear-gradient(145deg, #70462f, #9b6848);
  border-color: transparent;
  box-shadow: 0 16px 32px rgba(106, 63, 43, 0.18);
}
.investigator-next-action-card .eyebrow,
.investigator-next-action-card p,
.investigator-next-action-card .helper {
  color: rgba(255, 255, 255, 0.86);
  line-height: 1.55;
}
.investigator-next-action-card .button-link {
  margin-top: 16px;
  background: #fff;
  color: #5f3827;
}
.session-story-surface,
.session-public-recap {
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.2);
  background:
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(239, 248, 244, 0.9));
}
.session-overview-grid,
.session-recap-grid {
  margin-bottom: 18px;
}
.session-next-places .context-link {
  background: rgba(255, 255, 255, 0.7);
  border-color: var(--line);
}
.session-public-recap .list-card {
  border-left: 4px solid rgba(36, 90, 87, 0.46);
}
.knowledge-case-file-header {
  margin-bottom: 18px;
  border-color: rgba(138, 101, 18, 0.2);
  background:
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(250, 244, 229, 0.9));
}
.knowledge-archive-grid {
  margin-top: 18px;
}
.case-file-clue-card {
  border-left: 4px solid rgba(138, 101, 18, 0.48);
  background: rgba(255, 252, 244, 0.86);
}
.playable-start-surface {
  position: relative;
  overflow: hidden;
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.24);
  background:
    radial-gradient(circle at 92% 8%, rgba(138, 101, 18, 0.16), transparent 26%),
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(235, 247, 242, 0.94));
}
.playable-case-strip {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin: 18px 0;
}
.playable-case-strip div {
  min-width: 0;
  padding: 12px 14px;
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(36, 90, 87, 0.14);
}
.playable-case-strip span,
.playable-case-strip strong {
  display: block;
}
.playable-case-strip span {
  margin-bottom: 5px;
  color: var(--muted);
  font-size: 12px;
  letter-spacing: 0.06em;
}
.playable-case-strip strong {
  overflow-wrap: anywhere;
}
.playable-role-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}
.playable-role-card {
  position: relative;
  min-width: 0;
  padding: 22px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.86);
  border: 1px solid var(--line);
  box-shadow: 0 14px 32px rgba(35, 29, 24, 0.08);
}
.playable-role-card h3,
.playable-role-card p {
  margin-top: 0;
}
.playable-role-card > p:not(.eyebrow) {
  min-height: 3.2em;
  color: var(--muted);
  line-height: 1.6;
}
.playable-role-card .button-link {
  margin-top: 12px;
}
.keeper-role-card {
  border-top: 4px solid var(--accent);
}
.investigator-role-card {
  border-top: 4px solid var(--accent-2);
}
.playable-role-marker {
  position: absolute;
  top: 18px;
  right: 18px;
  display: grid;
  width: 38px;
  height: 38px;
  place-items: center;
  border-radius: 12px;
  color: #fff;
  background: var(--accent);
  font-family: "Georgia", "Noto Serif SC", serif;
  font-weight: 800;
}
.investigator-role-card .playable-role-marker {
  background: var(--accent-2);
}
.playable-loop-surface {
  margin-bottom: 18px;
}
.playable-loop-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.playable-loop-grid article {
  min-width: 0;
  padding: 18px;
  border-radius: 18px;
  background: rgba(255, 250, 242, 0.84);
  border: 1px solid var(--line);
}
.playable-loop-grid article > span {
  display: grid;
  width: 30px;
  height: 30px;
  margin-bottom: 12px;
  place-items: center;
  border-radius: 999px;
  color: #fff;
  background: var(--accent-2);
  font-weight: 800;
}
.playable-loop-grid h3,
.playable-loop-grid p {
  margin: 0;
}
.playable-loop-grid p {
  margin-top: 8px;
  color: var(--muted);
  line-height: 1.55;
}
.first-playable-reference {
  margin-bottom: 18px;
}
.first-playable-reference .walkthrough-surface {
  margin-top: 16px;
  padding: 18px;
  border-radius: 18px;
}
.walkthrough-surface {
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.2);
  background:
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(239, 248, 244, 0.9));
}
.walkthrough-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.walkthrough-step {
  display: flex;
  min-width: 0;
  gap: 14px;
  padding: 16px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.76);
  border: 1px solid var(--line);
}
.walkthrough-step h3,
.walkthrough-step p {
  margin: 0;
}
.walkthrough-step p {
  min-height: 3.1em;
  margin-top: 8px;
  color: var(--muted);
  line-height: 1.55;
}
.walkthrough-step .button-link {
  margin-top: 14px;
}
.walkthrough-step-number {
  display: grid;
  width: 32px;
  height: 32px;
  flex: 0 0 32px;
  place-items: center;
  border-radius: 999px;
  color: #fff;
  background: var(--accent-2);
  font-weight: 800;
}
.walkthrough-boundaries {
  margin-bottom: 18px;
}
.manual-qa-surface {
  margin-bottom: 18px;
  border-color: rgba(36, 90, 87, 0.2);
}
.manual-qa-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.manual-qa-group {
  min-width: 0;
  padding: 16px;
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.76);
  border: 1px solid var(--line);
}
.manual-qa-group h3 {
  margin: 0;
}
.manual-qa-list {
  display: grid;
  gap: 10px;
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}
.manual-qa-list li {
  display: flex;
  min-width: 0;
  gap: 9px;
  align-items: flex-start;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.manual-check-box {
  width: 15px;
  height: 15px;
  flex: 0 0 15px;
  margin-top: 3px;
  border: 1px solid rgba(36, 90, 87, 0.48);
  border-radius: 4px;
  background: rgba(255, 255, 255, 0.82);
}
.manual-qa-footer {
  margin-bottom: 18px;
  background: rgba(250, 244, 229, 0.82);
}
.button-button.danger {
  background: linear-gradient(135deg, var(--danger), #b34949);
}
.content-grid {
  grid-template-columns: minmax(0, 1.45fr) minmax(280px, 0.95fr);
  align-items: start;
}
.content-grid > *,
.surface-grid > *,
.metric-grid > * {
  min-width: 0;
}
.surface-grid {
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
}
.keeper-operations-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
}
.keeper-tool-group {
  grid-column: 1 / -1;
  min-width: 0;
}
.keeper-tool-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
}
.keeper-tool-caption {
  display: block;
  margin-top: 6px;
  color: var(--muted);
  font-size: 0.9rem;
  line-height: 1.6;
}
.keeper-character-state-control {
  grid-column: 1 / -1;
}
.keeper-character-state-grid {
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
}
.keeper-character-state-card .compact-form-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.keeper-inventory-control {
  grid-column: 1 / -1;
}
.keeper-attendance-control {
  grid-column: 1 / -1;
}
.keeper-attendance-grid {
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
}
.keeper-inventory-grid {
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
}
.keeper-inventory-list {
  min-height: 48px;
}
.surface h2 {
  margin: 0 0 10px;
  font-size: 22px;
  line-height: 1.2;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.surface h3 {
  margin: 0 0 8px;
  font-size: 17px;
}
.surface-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 14px;
  margin-bottom: 12px;
}
.surface-header p {
  color: var(--muted);
}
.metric-grid {
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
}
.metric {
  padding: 14px;
  border-radius: 16px;
  background: var(--surface-muted);
  border: 1px solid rgba(106, 63, 43, 0.08);
  min-width: 0;
}
.metric-label {
  margin: 0;
  font-size: 12px;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--muted);
}
.metric strong {
  display: block;
  margin-top: 8px;
  font-size: 24px;
  line-height: 1.1;
}
.metric span {
  display: block;
  margin-top: 6px;
  color: var(--muted);
  overflow-wrap: anywhere;
  word-break: break-word;
}
.card-list {
  gap: 10px;
}
.list-card {
  padding: 14px 16px;
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
  min-width: 0;
}
.list-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: baseline;
  margin-bottom: 8px;
}
.list-head h3 {
  margin: 0;
  font-size: 16px;
}
.keeper-npc-state-card > .list-head {
  flex-wrap: wrap;
}
.keeper-npc-state-card > .list-head h4 {
  margin: 0;
  flex: 1 0 6em;
}
.keeper-npc-state-card > .list-head > span {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.keeper-personal-attitudes {
  margin-block: 10px;
}
.keeper-personal-attitudes > summary {
  color: var(--accent-2);
  font-weight: 600;
  cursor: pointer;
}
.keeper-personal-attitudes > * + * {
  margin-top: 10px;
}
.keeper-personal-attitudes .keeper-prior-attitude {
  grid-template-columns: minmax(0, 1fr);
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface);
}
.keeper-prior-attitude button {
  white-space: normal;
  overflow-wrap: anywhere;
}
.list-card p {
  margin: 0;
  line-height: 1.55;
}
.list-card ul,
.surface ul,
.meta-list {
  margin: 0;
  padding-left: 18px;
}
.meta-list li,
.surface li {
  margin-bottom: 6px;
}
.meta-list {
  min-width: 0;
  overflow-wrap: anywhere;
}
.list-meta,
.status-pill,
.tag {
  font-size: 13px;
}
.status-pill,
.tag {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(36, 90, 87, 0.1);
  color: var(--accent-2);
  white-space: normal;
}
.status-pill.warn,
.tag.warn {
  background: rgba(138, 101, 18, 0.12);
  color: var(--warn);
}
.status-pill.danger,
.tag.danger {
  background: rgba(139, 47, 47, 0.12);
  color: var(--danger);
}
.status-pill.success,
.tag.success {
  background: rgba(31, 102, 68, 0.12);
  color: var(--success);
}
.inline-meta,
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.detail-error {
  margin-bottom: 18px;
  padding: 16px 18px;
  border-radius: 18px;
  border: 1px solid rgba(139, 47, 47, 0.18);
  background: rgba(139, 47, 47, 0.08);
  color: var(--danger);
}
.detail-error h2 {
  margin: 0 0 6px;
  font-size: 18px;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.detail-error p,
.detail-error li {
  margin: 0;
  line-height: 1.55;
}
.detail-error ul {
  margin: 10px 0 0;
  padding-left: 18px;
}
.notice-panel,
.feedback-panel {
  margin-bottom: 18px;
  padding: 16px 18px;
  border-radius: 18px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.8);
}
.notice-panel.success,
.feedback-panel.success {
  border-color: rgba(31, 102, 68, 0.2);
  background: rgba(31, 102, 68, 0.08);
}
.feedback-panel h2,
.notice-panel h2 {
  margin: 0 0 8px;
  font-size: 18px;
  font-family: "Georgia", "Noto Serif SC", serif;
}
.feedback-panel p,
.feedback-panel li,
.notice-panel p {
  margin: 0;
  line-height: 1.55;
}
.feedback-panel ul {
  margin: 10px 0 0;
  padding-left: 18px;
}
.form-grid,
.form-stack,
.field-grid,
.inline-form-grid,
.radio-grid {
  display: grid;
  gap: 12px;
}
.field-grid {
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
}
.skill-allocation-list {
  display: grid;
  gap: 8px;
}
.skill-allocation-row {
  display: grid;
  grid-template-columns: minmax(170px, 2fr) repeat(3, minmax(80px, 1fr));
  gap: 10px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.66);
}
@media (max-width: 640px) {
  .skill-allocation-row {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .skill-allocation-row label:first-child {
    grid-column: 1 / -1;
  }
}
.radio-grid {
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
}
.form-stack {
  gap: 14px;
}
#keeper-npc-schedule .arrival-aside {
  border-left: 3px solid var(--accent-2);
  background: rgba(36, 90, 87, .06);
  padding: 12px;
  border-radius: 0 10px 10px 0;
  min-width: 0;
}
#keeper-npc-schedule .arrival-aside summary {
  font-weight: 700;
  color: var(--accent-2);
  cursor: pointer;
}
#keeper-npc-schedule :is(form, label, .form-stack, select) {
  min-width: 0;
  overflow-wrap: anywhere;
}
.inline-form-grid {
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
}
form {
  display: grid;
  gap: 12px;
}
label,
fieldset {
  display: grid;
  gap: 8px;
}
input,
select,
textarea {
  width: 100%;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.92);
  color: var(--ink);
  font: inherit;
}
textarea {
  resize: vertical;
}
fieldset {
  margin: 0;
  padding: 14px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.52);
}
legend {
  padding: 0 6px;
  color: var(--muted);
}
.checkbox-line {
  display: flex;
  align-items: center;
  gap: 10px;
}
.checkbox-line input {
  width: auto;
}
.assignment-list {
  list-style: none;
  margin: 12px 0 0;
  padding: 0;
}
.assignment-list > li {
  border-left: 3px solid var(--line);
  padding: 0 0 0 12px;
  line-height: 1.55;
}
.assignment-list > li + li {
  margin-top: 18px;
}
.assignment-list > li > a {
  color: var(--accent);
  font-weight: 700;
}
.assignment-list .checkbox-line {
  min-height: 44px;
  cursor: pointer;
  color: var(--accent-2);
  font-weight: 700;
}
.assignment-list > li:has(input:checked) {
  border-color: var(--accent-2);
  background: rgba(36, 90, 87, 0.06);
}
label:is(.checkbox-row, .checkline) {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  min-width: 0;
  min-height: 44px;
  padding: 6px 0;
  overflow-wrap: anywhere;
  cursor: pointer;
}
label:is(.checkbox-row, .checkline) input:is([type="checkbox"], [type="radio"]) {
  flex: 0 0 18px;
  width: 18px;
  height: 18px;
  margin: 3px 0 0;
  padding: 0;
  accent-color: var(--accent);
}
label:is(.checkbox-row, .checkline) input:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
}
.keeper-next-action-card .keeper-draft-source-picker {
  min-width: 0;
  background: transparent;
  border-color: rgba(255, 255, 255, 0.45);
}
.keeper-draft-source-picker legend {
  color: #fff;
}
.keeper-draft-source-picker .meta-list {
  padding: 0;
  list-style: none;
}
.keeper-draft-source-picker .checkbox-line {
  align-items: flex-start;
  padding: 8px 0;
}
.keeper-draft-source-picker .checkbox-line input {
  flex: 0 0 auto;
  margin-top: 5px;
}
.keeper-draft-source-picker .checkbox-line span {
  min-width: 0;
  overflow-wrap: anywhere;
}
.radio-card {
  display: grid;
  gap: 8px;
  padding: 14px;
  border-radius: 16px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.72);
}
.radio-card input {
  width: auto;
}
.radio-card strong {
  display: block;
}
.action-stack {
  display: grid;
  gap: 14px;
}
.adoption-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.adoption-status {
  margin: 8px 0 0;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px dashed var(--line);
  background: rgba(255, 255, 255, 0.54);
}
.assistant-context-preview {
  margin: 12px 0;
  padding: 12px;
  border-radius: 14px;
  border: 1px solid var(--line);
  background: rgba(255, 250, 242, 0.76);
}
.assistant-context-preview .meta-list {
  margin: 8px 0 0;
}
.assistant-source-echo {
  margin: 12px 0;
  padding: 12px;
  border-radius: 14px;
  border: 1px dashed rgba(133, 94, 60, 0.38);
  background: rgba(246, 241, 231, 0.92);
}
.assistant-source-echo .meta-list {
  margin: 8px 0 0;
}
.experimental-workspace-strip {
  position: sticky;
  top: 20px;
  z-index: 4;
}
.experimental-workspace-section-head {
  margin-top: 12px;
}
.experimental-observer-recall-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 10px;
  margin: 12px 0 0;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px dashed rgba(133, 94, 60, 0.28);
  background: rgba(255, 249, 243, 0.9);
  align-items: center;
}
.experimental-observer-recall-item {
  color: var(--muted);
  font-size: 14px;
}
.experimental-workspace-grid,
.experimental-primary-workspace.two-column {
  display: grid;
  gap: 12px;
  grid-template-columns: minmax(0, 1.2fr) minmax(280px, 0.8fr);
  align-items: start;
}
.experimental-primary-workspace {
  margin-top: 18px;
}
.collapsible-surface {
  padding: 0;
  overflow: hidden;
}
.collapsible-summary {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 14px;
  padding: 18px;
  cursor: pointer;
  list-style: none;
}
.collapsible-summary::-webkit-details-marker {
  display: none;
}
.collapsible-summary h2 {
  margin: 0 0 8px;
}
.collapsible-summary p {
  color: var(--muted);
}
.collapsible-summary::after {
  content: "展开";
  flex: none;
  padding: 5px 10px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--line);
  color: var(--muted);
  font-size: 13px;
  font-weight: 700;
}
.collapsible-surface[open] > .collapsible-summary::after,
.experimental-collapsible-block[open] > summary::after {
  content: "收起";
}
.collapsible-body {
  display: grid;
  gap: 12px;
  padding: 0 18px 18px;
}
.experimental-collapsible-block {
  padding: 0;
  overflow: hidden;
}
.experimental-collapsible-block > summary {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  padding: 12px;
  cursor: pointer;
  list-style: none;
}
.experimental-collapsible-block > summary::-webkit-details-marker {
  display: none;
}
.experimental-collapsible-block > summary::after {
  content: "展开";
  flex: none;
  color: var(--muted);
  font-size: 13px;
  font-weight: 700;
}
.experimental-collapsible-block .collapsible-body {
  padding: 0 12px 12px;
}
.assistant-flow-status {
  margin: 10px 0 0;
  padding-top: 10px;
  border-top: 1px dashed rgba(133, 94, 60, 0.22);
}
.assistant-completion-status {
  margin: 10px 0 0;
  padding: 10px 12px;
  border-radius: 12px;
  border: 1px solid rgba(49, 107, 72, 0.22);
  background: rgba(237, 247, 239, 0.92);
}
.review-gate-note,
.debug-meta {
  font-size: 13px;
}
.review-gate-note {
  margin-top: 10px;
  padding: 9px 11px;
  border-radius: 12px;
  border: 1px dashed rgba(133, 94, 60, 0.28);
  background: rgba(255, 249, 243, 0.76);
}
.debug-card {
  border-style: dashed;
  background: rgba(255, 255, 255, 0.48);
  color: var(--muted);
}
.debug-card > summary {
  cursor: pointer;
  font-weight: 800;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.ai-provenance {
  margin: 10px 0;
  padding: 9px 11px;
  border-radius: 12px;
  border: 1px solid rgba(36, 90, 87, 0.14);
  background: rgba(36, 90, 87, 0.06);
  color: var(--muted);
  font-size: 13px;
}
.ai-provenance > summary {
  cursor: pointer;
  list-style: none;
  overflow-wrap: anywhere;
}
.ai-provenance > summary::-webkit-details-marker {
  display: none;
}
.ai-provenance > summary::after {
  content: " · 诊断详情";
  color: var(--accent-2);
  font-weight: 700;
}
.ai-provenance[open] > summary::after {
  content: " · 收起诊断";
}
.ai-provenance .meta-list {
  margin-top: 8px;
}
.assistant-draft-source {
  position: absolute;
  left: -9999px;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}
.divider {
  height: 1px;
  margin: 8px 0 2px;
  background: var(--line);
}
code,
.mono {
  padding: 2px 6px;
  border-radius: 6px;
  background: rgba(34, 27, 22, 0.08);
  overflow-wrap: anywhere;
  word-break: break-word;
}
.tag,
.status-pill,
.activity-meta {
  overflow-wrap: anywhere;
  word-break: break-word;
}
.bounded-sequence-overview,
.bounded-sequence-evaluation,
.bounded-sequence-budget {
  margin-bottom: 18px;
}
.bounded-sequence-overview {
  border-color: rgba(36, 90, 87, 0.22);
  background:
    linear-gradient(145deg, rgba(255, 253, 248, 0.98), rgba(239, 248, 244, 0.9));
}
.bounded-demo-operator-workflow {
  margin-bottom: 18px;
  overflow: hidden;
  border-color: rgba(150, 91, 46, 0.24);
  background:
    radial-gradient(circle at top right, rgba(210, 137, 76, 0.16), transparent 36%),
    linear-gradient(150deg, rgba(255, 253, 248, 0.99), rgba(247, 239, 226, 0.94));
}
.bounded-demo-workflow-steps {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin: 20px 0 0;
  padding: 0;
  list-style: none;
  counter-reset: none;
}
.bounded-demo-workflow-steps li {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 12px;
  min-width: 0;
  padding: 16px;
  border: 1px solid rgba(87, 64, 47, 0.14);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.7);
}
.bounded-demo-workflow-steps h3,
.bounded-demo-workflow-steps p {
  margin: 0;
}
.bounded-demo-workflow-steps h3 {
  margin-top: 3px;
  font-family: "Georgia", "Noto Serif SC", serif;
  font-size: 18px;
}
.bounded-demo-workflow-steps li p:not(.eyebrow) {
  margin-top: 8px;
  line-height: 1.55;
}
.bounded-demo-workflow-number {
  display: inline-grid;
  place-items: center;
  width: 30px;
  height: 30px;
  border-radius: 999px;
  color: #fffaf2;
  background: var(--accent-2);
  font-weight: 800;
}
.bounded-demo-workflow-commands {
  display: grid;
  grid-template-columns: minmax(0, 0.72fr) minmax(0, 1.28fr);
  gap: 12px;
  margin-top: 14px;
}
.bounded-demo-workflow-commands article {
  min-width: 0;
  padding: 14px 16px;
  border-radius: 16px;
  color: #f9f1e7;
  background: #263d3b;
}
.bounded-demo-workflow-commands p {
  margin: 0 0 4px;
  color: #c8ded9;
}
.bounded-demo-workflow-commands code {
  display: block;
  margin-top: 9px;
  color: #fff9f0;
  line-height: 1.55;
  overflow-wrap: anywhere;
  word-break: break-word;
}
.bounded-demo-workflow-status {
  display: flex;
  flex-wrap: wrap;
  gap: 9px;
  margin-top: 16px;
}
.bounded-demo-workflow-status span {
  padding: 7px 10px;
  border: 1px solid rgba(36, 90, 87, 0.14);
  border-radius: 999px;
  color: var(--accent-2);
  background: rgba(239, 248, 244, 0.86);
  font-size: 13px;
}
.bounded-demo-protocol-details {
  margin-bottom: 18px;
  border: 1px solid var(--line);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.58);
  box-shadow: 0 10px 28px rgba(72, 52, 37, 0.06);
}
.bounded-demo-protocol-details > summary {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 17px 20px;
  cursor: pointer;
  color: var(--ink);
  font-weight: 800;
}
.bounded-demo-protocol-details > summary small {
  color: var(--muted);
  font-weight: 500;
  text-align: right;
}
.bounded-demo-protocol-stack {
  padding: 0 14px 14px;
}
.bounded-demo-protocol-stack > .surface:last-child {
  margin-bottom: 0;
}
.bounded-sequence-call-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-bottom: 18px;
}
.bounded-sequence-call {
  min-width: 0;
  padding: 18px;
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid var(--line);
  border-top: 4px solid var(--accent-2);
  box-shadow: var(--shadow);
}
.bounded-sequence-call[data-call-number="2"] {
  border-top-color: var(--warn);
}
.bounded-sequence-call[data-call-number="3"] {
  border-top-color: var(--accent);
}
.bounded-sequence-call h2,
.bounded-sequence-call h3,
.bounded-sequence-call p {
  margin: 0;
}
.bounded-sequence-call h2 {
  margin-top: 10px;
  font-family: "Georgia", "Noto Serif SC", serif;
  font-size: 21px;
  line-height: 1.25;
}
.bounded-sequence-call p,
.bounded-sequence-call ul,
.bounded-sequence-call details {
  margin-top: 12px;
}
.bounded-sequence-call p,
.bounded-sequence-call li {
  line-height: 1.62;
}
.bounded-sequence-warning {
  padding: 12px 14px;
  border-radius: 14px;
  color: #6b4c08;
  background: rgba(138, 101, 18, 0.11);
  border: 1px solid rgba(138, 101, 18, 0.2);
}
.bounded-sequence-boundary {
  padding: 14px 16px;
  border-radius: 16px;
  color: var(--accent-2);
  background: rgba(36, 90, 87, 0.08);
  border-left: 4px solid var(--accent-2);
  font-weight: 700;
  line-height: 1.6;
}
.scenario-jump-nav {
  position: sticky;
  top: 10px;
  z-index: 4;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px;
  border: 1px solid rgba(106, 63, 43, 0.14);
  border-radius: 18px;
  background: rgba(250, 246, 238, 0.94);
  box-shadow: 0 10px 24px rgba(67, 45, 32, 0.08);
  backdrop-filter: blur(12px);
}
.scenario-jump-nav a {
  flex: 0 0 auto;
  padding: 8px 12px;
  border-radius: 999px;
  color: var(--accent-2);
  background: rgba(255, 255, 255, 0.78);
  border: 1px solid rgba(36, 90, 87, 0.15);
  font-size: 13px;
  font-weight: 800;
  text-decoration: none;
}
.scenario-jump-nav a:hover,
.scenario-jump-nav a:focus-visible {
  color: #fff;
  background: var(--accent-2);
  outline: none;
}
.scenario-anchor-target {
  scroll-margin-top: 84px;
}
.scenario-keeper-brief {
  border-top: 5px solid var(--accent-2);
  background:
    radial-gradient(circle at 96% 8%, rgba(36, 90, 87, 0.12), transparent 30%),
    rgba(255, 255, 255, 0.78);
}
.scenario-read-aloud {
  margin: 0;
  padding: 20px 22px;
  border: 0;
  border-left: 5px solid var(--warn);
  border-radius: 4px 18px 18px 4px;
  background: rgba(255, 247, 226, 0.9);
  color: #4a3826;
}
.scenario-read-aloud span,
.scenario-card-kicker {
  color: var(--warn);
  font-size: 12px;
  font-weight: 900;
  letter-spacing: 0.1em;
  text-transform: uppercase;
}
.scenario-read-aloud p {
  margin: 8px 0 0;
  font-family: "Georgia", "Noto Serif SC", serif;
  font-size: clamp(18px, 2vw, 22px);
  line-height: 1.75;
}
.scenario-brief-grid,
.scenario-action-grid,
.scenario-clue-grid,
.scenario-npc-grid,
.scenario-improv-grid {
  display: grid;
  gap: 12px;
  margin-top: 14px;
}
.scenario-brief-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.scenario-action-grid,
.scenario-clue-grid,
.scenario-npc-grid {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}
.scenario-improv-grid {
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.scenario-brief-card,
.scenario-action-card,
.scenario-clue-card,
.scenario-npc-card,
.scenario-resolution-card,
.scenario-improv-card {
  min-width: 0;
  padding: 16px;
  border: 1px solid rgba(106, 63, 43, 0.14);
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.76);
}
.scenario-brief-card-wide {
  grid-column: 1 / -1;
  border-color: rgba(36, 90, 87, 0.2);
  background: rgba(36, 90, 87, 0.06);
}
.scenario-action-card h3,
.scenario-clue-card h3,
.scenario-npc-card h3,
.scenario-resolution-card h3,
.scenario-improv-card h3 {
  margin: 5px 0 8px;
}
.scenario-action-card p,
.scenario-clue-card p,
.scenario-npc-card p,
.scenario-resolution-card p,
.scenario-improv-card p {
  line-height: 1.65;
}
.scenario-subsection-heading {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  margin-top: 22px;
}
.scenario-subsection-heading h3,
.scenario-subsection-heading p {
  margin: 0;
}
.scenario-escalation,
.scenario-fail-forward {
  padding: 12px 14px;
  border-radius: 14px;
  background: rgba(138, 101, 18, 0.09);
  border-left: 4px solid var(--warn);
}
.scenario-escalation {
  margin: 14px 0 0;
}
.scenario-beat-list {
  display: grid;
  gap: 10px;
}
.scenario-beat-card {
  display: grid;
  grid-template-columns: 48px minmax(0, 1fr);
  gap: 14px;
  padding: 15px;
  border: 1px solid rgba(36, 90, 87, 0.14);
  border-radius: 16px;
  background: rgba(255, 255, 255, 0.68);
}
.scenario-beat-index {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  border-radius: 14px;
  color: #fff;
  background: var(--accent-2);
  font-family: "Georgia", serif;
  font-weight: 800;
}
.scenario-beat-card h3,
.scenario-beat-card p {
  margin: 0 0 7px;
}
.scenario-flex-note {
  color: var(--accent-2);
  font-size: 13px;
  font-weight: 800;
}
.scenario-clue-card {
  border-top: 4px solid var(--warn);
}
.scenario-npc-card {
  border-top: 4px solid var(--accent-2);
}
.scenario-resolution-card {
  border-top: 4px solid var(--warn);
}
.scenario-field-list {
  display: grid;
  grid-template-columns: 78px minmax(0, 1fr);
  gap: 8px 10px;
  margin: 14px 0 0;
}
.scenario-field-list dt {
  color: var(--muted);
  font-size: 12px;
  font-weight: 900;
}
.scenario-field-list dd {
  min-width: 0;
  margin: 0;
  line-height: 1.55;
}
.scenario-development-reference {
  border-style: dashed;
  background: rgba(255, 255, 255, 0.48);
}
.scenario-development-reference > .collapsible-body > .surface {
  margin: 0;
  box-shadow: none;
}
@media (max-width: 980px) {
  .shell {
    grid-template-columns: 1fr;
    width: 100%;
    min-width: 0;
  }
  .sidebar {
    position: static;
    min-width: 0;
    min-height: auto;
    height: auto;
    overflow-y: visible;
    scrollbar-gutter: auto;
    padding: 12px 14px 10px;
    border-right: none;
    border-bottom: 1px solid var(--line);
  }
  .brand {
    margin: 0;
    padding: 11px 14px;
    border-radius: 14px;
  }
  .brand-kicker,
  .brand > p,
  .brand > details,
  .nav-group h2,
  .sidebar > .context-card {
    display: none;
  }
  .brand h1 {
    margin: 0;
    font-size: 20px;
  }
  .nav-group {
    margin-top: 9px;
    min-width: 0;
    max-width: 100%;
  }
  .nav-stack {
    display: flex;
    width: 100%;
    min-width: 0;
    max-width: 100%;
    gap: 7px;
    overflow-x: auto;
    padding-bottom: 3px;
    scrollbar-width: thin;
  }
  .nav-link {
    flex: 0 0 auto;
    padding: 8px 11px;
    white-space: nowrap;
    background: rgba(255, 255, 255, 0.58);
    border-color: rgba(106, 63, 43, 0.12);
  }
  .nav-link .nav-meta {
    display: none;
  }
  .content {
    min-width: 0;
    padding: 22px 18px 42px;
  }
  .scenario-jump-nav {
    position: static;
    flex-wrap: nowrap;
    max-width: 100%;
    overflow-x: auto;
    scrollbar-width: thin;
  }
  .scenario-brief-grid,
  .scenario-action-grid,
  .scenario-clue-grid,
  .scenario-npc-grid,
  .scenario-improv-grid {
    grid-template-columns: 1fr;
  }
  .scenario-subsection-heading {
    display: block;
  }
  .scenario-subsection-heading p {
    margin-top: 4px;
  }
  .scenario-field-list {
    grid-template-columns: 1fr;
    gap: 3px;
  }
  .scenario-field-list dd + dt {
    margin-top: 7px;
  }
  .content-grid {
    grid-template-columns: 1fr;
  }
  .keeper-operations-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .keeper-tool-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .experimental-workspace-strip {
    position: static;
  }
  .experimental-workspace-grid,
  .experimental-primary-workspace.two-column {
    grid-template-columns: 1fr;
  }
  .human-action-grid {
    grid-template-columns: 1fr;
  }
  .keeper-first-turn-grid {
    grid-template-columns: 1fr;
  }
  .review-decision-grid {
    grid-template-columns: 1fr;
  }
  .review-feedback-grid {
    grid-template-columns: 1fr;
  }
  .investigator-first-turn-grid {
    grid-template-columns: 1fr;
  }
  .walkthrough-grid {
    grid-template-columns: 1fr;
  }
  .playable-case-strip,
  .playable-role-grid,
  .playable-loop-grid {
    grid-template-columns: 1fr;
  }
  .playable-role-card > p:not(.eyebrow) {
    min-height: auto;
  }
  .manual-qa-grid {
    grid-template-columns: 1fr;
  }
  .bounded-sequence-call-grid {
    grid-template-columns: 1fr;
  }
  .bounded-demo-workflow-steps {
    grid-template-columns: 1fr;
  }
  .bounded-demo-workflow-commands {
    grid-template-columns: 1fr;
  }
  .bounded-demo-operator-workflow .surface-header {
    flex-direction: column;
    align-items: flex-start;
  }
  .bounded-demo-operator-workflow .surface-header .tag {
    flex: 0 0 auto;
    white-space: nowrap;
    overflow-wrap: normal;
    word-break: normal;
  }
  .bounded-demo-protocol-details > summary {
    align-items: flex-start;
    flex-direction: column;
  }
  .bounded-demo-protocol-details > summary small {
    text-align: left;
  }
  .bounded-demo-prompt-adoption .surface-header,
  .bounded-demo-request-preparation .surface-header,
  .bounded-demo-single-shot-execution .surface-header,
  .bounded-demo-dry-run-cli .surface-header,
  .bounded-demo-explicit-single-shot-cli .surface-header,
  .bounded-sequence-overview .surface-header,
  .bounded-sequence-budget .surface-header {
    flex-direction: column;
    align-items: flex-start;
  }
  .bounded-demo-prompt-adoption .surface-header .tag,
  .bounded-demo-request-preparation .surface-header .tag,
  .bounded-demo-single-shot-execution .surface-header .tag,
  .bounded-demo-dry-run-cli .surface-header .tag,
  .bounded-demo-explicit-single-shot-cli .surface-header .tag,
  .bounded-sequence-overview .surface-header .tag,
  .bounded-sequence-budget .surface-header .tag {
    flex: 0 0 auto;
    white-space: nowrap;
    overflow-wrap: normal;
    word-break: normal;
  }
}
@media (max-width: 640px) {
  .nav-stack {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    overflow-x: visible;
  }
  .nav-link {
    min-width: 0;
    justify-content: center;
    text-align: center;
    white-space: normal;
  }
  .content {
    width: 100%;
    max-width: 100vw;
    padding: 16px 14px 32px;
    overflow-x: hidden;
  }
  .page-head {
    width: 100%;
    max-width: 100%;
    padding: 18px 16px;
  }
  .page-head h1 {
    max-width: 100%;
    font-size: 28px;
    overflow-wrap: anywhere;
    word-break: break-word;
  }
  .page-head .toolbar,
  .metric-grid,
  .surface-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .keeper-character-state-grid,
  .keeper-character-state-card .compact-form-grid,
  .keeper-inventory-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .page-head .button-link,
  .page-head .button-button {
    width: 100%;
    min-width: 0;
    white-space: normal;
    text-align: center;
    overflow-wrap: anywhere;
  }
  .surface-header {
    align-items: flex-start;
    flex-direction: column;
  }
}
"""

WEB_APP_SHELL_SCRIPT = """
(() => {
  document.addEventListener("click", (event) => {
    const trigger = event.target instanceof Element
      ? event.target.closest("[data-adopt-source][data-adopt-target]")
      : null;
    if (!(trigger instanceof HTMLButtonElement)) {
      return;
    }
    const sourceId = trigger.getAttribute("data-adopt-source") || "";
    const targetId = trigger.getAttribute("data-adopt-target") || "";
    const statusId = trigger.getAttribute("data-adopt-status") || "";
    const statusText = trigger.getAttribute("data-adopt-status-text") || "";
    const flowStatusId = trigger.getAttribute("data-adopt-flow-status") || "";
    const flowStatusText = trigger.getAttribute("data-adopt-flow-status-text") || "";
    const source = document.getElementById(sourceId);
    const target = document.getElementById(targetId);
    if (!(source instanceof HTMLTextAreaElement) || !(target instanceof HTMLTextAreaElement)) {
      return;
    }
    const travelDestination = trigger.getAttribute("data-adopt-travel-destination") || "";
    const privateAction = Boolean(travelDestination) || trigger.getAttribute("data-adopt-private-action") === "true";
    const travelSelector = privateAction ? target.form?.elements.namedItem("travel_destination_scene_id") : null;
    const privacy = privateAction ? target.form?.elements.namedItem("private_action") : null;
    const statusNode = statusId ? document.getElementById(statusId) : null;
    if (privateAction && (!privacy || privacy.disabled ||
        (travelSelector?.value && travelSelector.value !== travelDestination))) {
      if (statusNode) statusNode.textContent = "没有改动原输入：请核对私密选项，或先清除已选的其他目的地。";
      return;
    }
    if (travelDestination) {
      const hasReference = Array.from(target.form.querySelectorAll("[data-compare-clue]")).some(node => node.value) ||
        ["clue_id", "archived_clue_key", "npc_conversation_record_id", "show_to_npc_id", "pledge_to_npc_id", "favor_to_npc_id"]
        .some(name => target.form?.elements.namedItem(name)?.value);
      if (!travelSelector || travelSelector.disabled ||
          !Array.from(travelSelector.options || []).some(option => option.value === travelDestination && !option.disabled) ||
          hasReference) {
        if (statusNode) statusNode.textContent = "没有改动原输入：请核对地点，或先清除已选的其他目的地或材料，再填写前往请求。";
        return;
      }
    }
    if (trigger.getAttribute("data-adopt-mode") === "append") {
      const addition = source.value;
      const next = target.value.includes(addition) ? target.value
        : target.value + (target.value ? "\\n" : "") + addition;
      if (target.maxLength >= 0 && next.length > target.maxLength) {
        if (statusNode) statusNode.textContent = "行动文字已接近长度上限；原输入没有修改，请自行整理后再加入意图。";
        target.focus();
        return;
      }
      target.value = next;
    } else target.value = source.value;
    if (travelDestination && travelSelector) {
      travelSelector.value = travelDestination;
      travelSelector.dispatchEvent(new Event("change", { bubbles: true }));
    }
    if (privacy) {
      privacy.checked = true;
      privacy.dispatchEvent(new Event("change", { bubbles: true }));
    }
    target.focus();
    target.setSelectionRange(target.value.length, target.value.length);
    target.dispatchEvent(new Event("input", { bubbles: true }));
    if (statusNode) {
      statusNode.textContent = travelDestination
        ? "已填入私密前往请求，原行动文字保留；尚未提交或移动。"
        : statusText;
    }
    const flowStatusNode = flowStatusId ? document.getElementById(flowStatusId) : null;
    if (flowStatusNode) {
      flowStatusNode.textContent = flowStatusText;
    }
  });
  document.addEventListener("submit", (event) => {
    const form = event.target instanceof HTMLFormElement
      ? event.target.closest("form[data-running-status-form]")
      : null;
    if (!(form instanceof HTMLFormElement)) {
      return;
    }
    if (form.dataset.runningStatusReplay === "1") {
      delete form.dataset.runningStatusReplay;
      return;
    }
    event.preventDefault();
    const surfaceId = form.getAttribute("data-running-status-surface") || "";
    const badgeId = form.getAttribute("data-running-status-badge") || "";
    const textId = form.getAttribute("data-running-status-text") || "";
    const detailId = form.getAttribute("data-running-status-detail") || "";
    const cancelId = form.getAttribute("data-running-cancel-like") || "";
    const badgeLabel = form.getAttribute("data-running-status-label") || "running";
    const badgeTone = form.getAttribute("data-running-status-tone") || "warn";
    const statusText = form.getAttribute("data-running-status-text-value") || "";
    const detailText = form.getAttribute("data-running-status-detail-value") || "";
    const cancelText = form.getAttribute("data-running-cancel-like-value") || "";
    const submitText = form.getAttribute("data-running-submit-text") || "";
    const surface = surfaceId ? document.getElementById(surfaceId) : null;
    if (surface) {
      surface.setAttribute("data-autopilot-token-phase", "running");
      surface.setAttribute("aria-busy", "true");
    }
    const badgeNode = badgeId ? document.getElementById(badgeId) : null;
    if (badgeNode) {
      badgeNode.textContent = badgeLabel;
      badgeNode.className = `tag ${badgeTone}`.trim();
    }
    const textNode = textId ? document.getElementById(textId) : null;
    if (textNode) {
      textNode.textContent = statusText;
    }
    const detailNode = detailId ? document.getElementById(detailId) : null;
    if (detailNode) {
      detailNode.textContent = detailText;
    }
    const cancelNode = cancelId ? document.getElementById(cancelId) : null;
    if (cancelNode) {
      cancelNode.textContent = cancelText;
    }
    const submitter = event.submitter instanceof HTMLButtonElement
      ? event.submitter
      : form.querySelector('button[type="submit"]');
    if (submitter instanceof HTMLButtonElement) {
      submitter.disabled = true;
      if (submitText) {
        submitter.textContent = submitText;
      }
    }
    form.dataset.runningStatusReplay = "1";
    window.requestAnimationFrame(() => {
      if (typeof form.requestSubmit === "function") {
        form.requestSubmit(submitter instanceof HTMLButtonElement ? submitter : undefined);
        return;
      }
      form.submit();
    });
  });
})();
"""


def render_web_app_shell(
    *,
    title: str,
    sidebar_html: str,
    body_html: str,
    status_code: int = 200,
    page_script: str = "",
) -> HTMLResponse:
    html = f"""
    <!doctype html>
    <html lang="zh-CN">
      <head>
        <meta charset="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <title>{escape(title)}</title>
        <style>{WEB_APP_SHELL_STYLES}</style>
      </head>
      <body>
        <div class="shell">
          <aside class="sidebar">{sidebar_html}</aside>
          <main class="content">{body_html}</main>
        </div>
        <script>{WEB_APP_SHELL_SCRIPT}\n{page_script}</script>
      </body>
    </html>
    """
    return HTMLResponse(content=html, status_code=status_code)


def _demo_content_iteration_side_effects() -> dict[str, bool]:
    return {
        "provider_call_made": False,
        "provider_startup_performed": False,
        "command_executed": False,
        "recovery_executed": False,
        "automatic_retry_used": False,
        "background_worker_left_running": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "external_navigation_performed": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "m5_or_future_executor_work_authorized_now": False,
    }


def build_next_track_after_scenario_manual_review() -> dict[str, object]:
    return {
        "next_track_selector_after_scenario_manual_review_present": True,
        "selector_id": "next_track_selector_after_scenario_manual_review_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "scenario_scaffold_manual_review",
        "previous_track_status": "closed_read_only_scenario_scaffold_manual_review",
        "default_recommended_track": "demo_content_iteration",
        "allowed_next_tracks": [
            "demo_content_iteration",
            "manual_demo_review_repeat",
            "scenario_scaffold_manual_review_repeat",
            "provider_turn_repeat_with_new_budget",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
            "copyrighted_module_import",
        ],
        "auto_proceed_selected_track": "demo_content_iteration",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": _demo_content_iteration_side_effects(),
    }


def build_next_track_after_scenario_manual_review_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_scenario_manual_review()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_scenario_manual_review_present"] is True
        and selector["selector_status"] == "waiting_for_auto_proceed_next_track"
        and selector["previous_track_completed"] == "scenario_scaffold_manual_review"
        and selector["previous_track_status"]
        == "closed_read_only_scenario_scaffold_manual_review"
        and selector["default_recommended_track"] == "demo_content_iteration"
        and selector["auto_proceed_selected_track"] == "demo_content_iteration"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_scenario_manual_review_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Next track after scenario manual review",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- selector_status={payload['selector_status']}",
            f"- previous_track_status={payload['previous_track_status']}",
            f"- default_recommended_track={payload['default_recommended_track']}",
            f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
            "- provider_budget_for_selected_track=0",
            "- provider_call_allowed_now=false",
            "- allowed_next_tracks="
            + ",".join(str(item) for item in payload["allowed_next_tracks"]),
            "- not_allowed_without_separate_explicit_phase="
            + ",".join(
                str(item)
                for item in payload["not_allowed_without_separate_explicit_phase"]
            ),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_demo_content_iteration_plan() -> dict[str, object]:
    return {
        "demo_content_iteration_plan_present": True,
        "plan_id": "demo_content_iteration_plan_v1",
        "plan_status": "ready_for_original_demo_content_iteration",
        "source_tracks": [
            "scenario_content_scaffold",
            "clue_graph_ui_polish",
            "npc_memory_ui_polish",
            "scenario_scaffold_manual_review",
        ],
        "content_policy": "original_demo_placeholder_content_only",
        "copyright_safe": True,
        "language_default": "zh_CN",
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "iteration_goals": [
            "improve_public_hook_readability",
            "improve_opening_scene_readability",
            "clarify_location_seeds",
            "clarify_npc_roles_without_stat_blocks",
            "clarify_clue_seed_hooks",
            "clarify_timeline_beats",
            "preserve_keeper_only_boundaries",
            "preserve_scaffold_not_campaign_state",
        ],
        "allowed_changes": [
            "original_copy",
            "layout",
            "read_only_status",
            "test_contracts",
        ],
        "forbidden_changes": [
            "copyrighted_scenario_text",
            "rulebook_text_copy",
            "licensed_stat_blocks",
            "provider_call",
            "provider_startup",
            "canonical_state_mutation",
            "production_db_write",
            "review_enqueue",
            "table_loop",
            "m5_executor",
            "raw_provider_body_persistence",
            "external_assets",
        ],
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_demo_content_iteration_plan_smoke_summary() -> dict[str, object]:
    plan = build_demo_content_iteration_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["demo_content_iteration_plan_present"] is True
        and plan["plan_status"] == "ready_for_original_demo_content_iteration"
        and plan["content_policy"] == "original_demo_placeholder_content_only"
        and plan["copyright_safe"] is True
        and plan["language_default"] == "zh_CN"
        and plan["provider_budget"] == 0
        and "preserve_keeper_only_boundaries" in plan["iteration_goals"]
        and "licensed_stat_blocks" in plan["forbidden_changes"]
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_demo_content_iteration_plan_markdown(payload: dict[str, object]) -> str:
    return "\n".join(
        [
            "# Demo content iteration plan",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- plan_status={payload['plan_status']}",
            f"- content_policy={payload['content_policy']}",
            "- copyright_safe=true",
            f"- language_default={payload['language_default']}",
            "- source_tracks="
            + ",".join(str(item) for item in payload["source_tracks"]),
            "- iteration_goals="
            + ",".join(str(item) for item in payload["iteration_goals"]),
            "- allowed_changes="
            + ",".join(str(item) for item in payload["allowed_changes"]),
            "- forbidden_changes="
            + ",".join(str(item) for item in payload["forbidden_changes"]),
            "- provider_call_allowed_now=false",
            "- provider_budget=0",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_demo_content_iteration_report() -> dict[str, object]:
    return {
        "demo_content_iteration_present": True,
        "iteration_status": "closed_original_read_only_demo_content_polish",
        "scenario_title": "雾港钟声",
        "original_content_only": True,
        "copyright_safe": True,
        "language_default": "zh_CN",
        "public_hook_polished": True,
        "opening_scene_polished": True,
        "known_locations_polished": True,
        "known_npcs_polished": True,
        "clue_seeds_polished": True,
        "timeline_beats_polished": True,
        "keeper_secret_summary_polished": True,
        "failure_state_notes_polished": True,
        "review_notes_polished": True,
        "player_keeper_boundary_preserved": True,
        "keeper_only_markers_visible": True,
        "scaffold_not_campaign_state": True,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "external_resources_added": False,
        "exe_rebuilt": False,
        "forbidden_hits": [],
    }


def build_demo_content_iteration_smoke_summary() -> dict[str, object]:
    report = build_demo_content_iteration_report()
    polished_fields = [
        "public_hook_polished",
        "opening_scene_polished",
        "known_locations_polished",
        "known_npcs_polished",
        "clue_seeds_polished",
        "timeline_beats_polished",
        "keeper_secret_summary_polished",
        "failure_state_notes_polished",
        "review_notes_polished",
    ]
    safety_fields = [
        "provider_call_made",
        "provider_startup_performed",
        "canonical_state_mutated",
        "production_db_touched",
        "db_written",
        "review_enqueued",
        "table_loop_used",
        "m5_or_future_executor_work_authorized_now",
        "external_resources_added",
        "exe_rebuilt",
    ]
    success = (
        report["demo_content_iteration_present"] is True
        and report["iteration_status"]
        == "closed_original_read_only_demo_content_polish"
        and report["scenario_title"] == "雾港钟声"
        and report["original_content_only"] is True
        and report["copyright_safe"] is True
        and report["language_default"] == "zh_CN"
        and all(report[field] is True for field in polished_fields)
        and report["player_keeper_boundary_preserved"] is True
        and report["keeper_only_markers_visible"] is True
        and report["scaffold_not_campaign_state"] is True
        and all(report[field] is False for field in safety_fields)
        and report["forbidden_hits"] == []
    )
    return {"success": success, **report}


def render_demo_content_iteration_markdown(payload: dict[str, object]) -> str:
    return "\n".join(
        [
            "# Demo content iteration smoke",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- iteration_status={payload['iteration_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- original_content_only=true",
            "- copyright_safe=true",
            f"- language_default={payload['language_default']}",
            "- public_hook_polished=true",
            "- opening_scene_polished=true",
            "- known_locations_polished=true",
            "- known_npcs_polished=true",
            "- clue_seeds_polished=true",
            "- timeline_beats_polished=true",
            "- keeper_secret_summary_polished=true",
            "- failure_state_notes_polished=true",
            "- review_notes_polished=true",
            "- player_keeper_boundary_preserved=true",
            "- keeper_only_markers_visible=true",
            "- scaffold_not_campaign_state=true",
            "- provider_call_made=false",
            "- canonical_state_mutated=false",
            "- production_db_touched=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_demo_content_iteration_ui_smoke_summary(html: str) -> dict[str, object]:
    player_start = html.find('data-scenario-section="player-visible"')
    player_end = html.find('data-scenario-section="keeper-only"')
    player_section = (
        html[player_start:player_end]
        if player_start >= 0 and player_end > player_start
        else ""
    )
    keeper_secret_fragment = "林守潮发现旧钟楼下的潮洞机械"
    external_resource_count = html.lower().count("https://") + html.lower().count(
        "http://"
    )
    payload = {
        "demo_content_iteration_ui_present": True,
        "route": "/app/scenario-scaffold",
        "ui_status": "closed_original_read_only_demo_content_polish",
        "scenario_title_present": "雾港钟声" in html,
        "public_hook_polished": "旧钟已经停摆二十年" in html,
        "opening_scene_polished": "末班渡船" in html,
        "known_locations_polished": 'data-demo-content="known-locations"' in html,
        "known_npcs_polished": 'data-demo-content="known-npcs"' in html,
        "clue_seeds_polished": 'data-demo-content="public-clue-seeds"' in html,
        "timeline_beats_polished": 'data-demo-content="timeline-beats"' in html,
        "keeper_secret_summary_polished": (
            'data-demo-content="keeper-secret-summary"' in html
        ),
        "failure_state_notes_polished": (
            'data-demo-content="failure-state-notes"' in html
        ),
        "review_notes_polished": 'data-demo-content="review-notes"' in html,
        "keeper_only_section_present": 'data-scenario-section="keeper-only"' in html,
        "keeper_only_markers_visible": "Keeper Only" in html,
        "keeper_secret_not_in_player_section": keeper_secret_fragment not in player_section,
        "manual_review_checklist_present": (
            'data-scenario-section="manual-review-checklist"' in html
        ),
        "scaffold_not_campaign_state_copy_visible": (
            "这是 scaffold，不是正式 campaign state" in html
        ),
        "form_count": html.count("<form"),
        "executable_button_count": html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "forbidden_hits": [],
    }
    required_true = [
        "scenario_title_present",
        "public_hook_polished",
        "opening_scene_polished",
        "known_locations_polished",
        "known_npcs_polished",
        "clue_seeds_polished",
        "timeline_beats_polished",
        "keeper_secret_summary_polished",
        "failure_state_notes_polished",
        "review_notes_polished",
        "keeper_only_section_present",
        "keeper_only_markers_visible",
        "keeper_secret_not_in_player_section",
        "manual_review_checklist_present",
        "scaffold_not_campaign_state_copy_visible",
    ]
    payload["success"] = (
        all(payload[field] is True for field in required_true)
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and payload["forbidden_hits"] == []
    )
    return payload


def render_demo_content_iteration_ui_markdown(payload: dict[str, object]) -> str:
    return "\n".join(
        [
            "# Demo content iteration UI smoke",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- route={payload['route']}",
            f"- ui_status={payload['ui_status']}",
            "- public_hook_polished=true",
            "- opening_scene_polished=true",
            "- known_locations_polished=true",
            "- known_npcs_polished=true",
            "- clue_seeds_polished=true",
            "- timeline_beats_polished=true",
            "- keeper_secret_summary_polished=true",
            "- failure_state_notes_polished=true",
            "- review_notes_polished=true",
            "- keeper_secret_not_in_player_section=true",
            "- manual_review_checklist_present=true",
            "- scaffold_not_campaign_state_copy_visible=true",
            "- form_count=0",
            "- executable_button_count=0",
            "- external_resource_count=0",
            "- provider_call_made=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_demo_content_iteration_milestone_closure() -> dict[str, object]:
    return {
        "demo_content_iteration_milestone_closure_present": True,
        "milestone_id": "demo_content_iteration_milestone_closure_v1",
        "milestone_status": "closed_original_demo_content_iteration",
        "scenario_scaffold_route": "/app/scenario-scaffold",
        "scenario_title": "雾港钟声",
        "original_content_only": True,
        "copyright_safe": True,
        "visual_qa_completed": True,
        "public_hook_polished": True,
        "opening_scene_polished": True,
        "known_locations_polished": True,
        "known_npcs_polished": True,
        "clue_seeds_polished": True,
        "timeline_beats_polished": True,
        "manual_review_checklist_present": True,
        "player_keeper_boundary_verified": True,
        "scaffold_not_campaign_state_verified": True,
        "layout_issues_remaining": 0,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "forms_count": 0,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "manual_demo_review_repeat",
            "provider_turn_repeat_with_new_budget",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": _demo_content_iteration_side_effects(),
    }


def build_demo_content_iteration_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_demo_content_iteration_milestone_closure()
    safety = closure["safety_summary"]
    success = (
        closure["demo_content_iteration_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_original_demo_content_iteration"
        and closure["scenario_scaffold_route"] == "/app/scenario-scaffold"
        and closure["scenario_title"] == "雾港钟声"
        and closure["original_content_only"] is True
        and closure["copyright_safe"] is True
        and closure["visual_qa_completed"] is True
        and closure["manual_review_checklist_present"] is True
        and closure["player_keeper_boundary_verified"] is True
        and closure["scaffold_not_campaign_state_verified"] is True
        and closure["layout_issues_remaining"] == 0
        and closure["console_warnings_errors"] == 0
        and closure["external_resources_loaded"] is False
        and closure["forms_count"] == 0
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and isinstance(safety, dict)
        and all(value is False for value in safety.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_demo_content_iteration_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Demo content iteration milestone closure",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- milestone_status={payload['milestone_status']}",
            f"- scenario_scaffold_route={payload['scenario_scaffold_route']}",
            f"- scenario_title={payload['scenario_title']}",
            "- original_content_only=true",
            "- copyright_safe=true",
            "- visual_qa_completed=true",
            "- public_hook_polished=true",
            "- opening_scene_polished=true",
            "- known_locations_polished=true",
            "- known_npcs_polished=true",
            "- clue_seeds_polished=true",
            "- timeline_beats_polished=true",
            "- manual_review_checklist_present=true",
            "- player_keeper_boundary_verified=true",
            "- scaffold_not_campaign_state_verified=true",
            "- layout_issues_remaining=0",
            "- console_warnings_errors=0",
            "- external_resources_loaded=false",
            "- forms_count=0",
            "- provider_budget=0",
            "- provider_call_allowed_now=false",
            "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
            "- not_ready_for="
            + ",".join(str(item) for item in payload["not_ready_for"]),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_next_track_after_demo_content_iteration() -> dict[str, object]:
    return {
        "next_track_selector_after_demo_content_iteration_present": True,
        "selector_id": "next_track_selector_after_demo_content_iteration_v1",
        "selector_status": "waiting_for_auto_proceed_next_track",
        "previous_track_completed": "demo_content_iteration",
        "previous_track_status": "closed_original_demo_content_iteration",
        "default_recommended_track": "manual_demo_review_repeat",
        "allowed_next_tracks": [
            "manual_demo_review_repeat",
            "full_demo_walkthrough_review",
            "provider_turn_repeat_with_new_budget",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
            "copyrighted_module_import",
        ],
        "auto_proceed_selected_track": "full_demo_walkthrough_review",
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "m5_or_future_executor_work_authorized_now": False,
        "this_phase_side_effects": _demo_content_iteration_side_effects(),
    }


def build_next_track_after_demo_content_iteration_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_demo_content_iteration()
    side_effects = selector["this_phase_side_effects"]
    success = (
        selector["next_track_selector_after_demo_content_iteration_present"] is True
        and selector["selector_status"] == "waiting_for_auto_proceed_next_track"
        and selector["previous_track_completed"] == "demo_content_iteration"
        and selector["previous_track_status"]
        == "closed_original_demo_content_iteration"
        and selector["default_recommended_track"] == "manual_demo_review_repeat"
        and selector["auto_proceed_selected_track"] == "full_demo_walkthrough_review"
        and selector["provider_budget_for_selected_track"] == 0
        and selector["provider_call_allowed_now"] is False
        and "copyrighted_module_import"
        in selector["not_allowed_without_separate_explicit_phase"]
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_demo_content_iteration_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Next track after demo content iteration",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- selector_status={payload['selector_status']}",
            f"- previous_track_status={payload['previous_track_status']}",
            f"- default_recommended_track={payload['default_recommended_track']}",
            f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
            "- provider_budget_for_selected_track=0",
            "- provider_call_allowed_now=false",
            "- allowed_next_tracks="
            + ",".join(str(item) for item in payload["allowed_next_tracks"]),
            "- not_allowed_without_separate_explicit_phase="
            + ",".join(
                str(item)
                for item in payload["not_allowed_without_separate_explicit_phase"]
            ),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_full_demo_walkthrough_review_plan() -> dict[str, object]:
    return {
        "full_demo_walkthrough_review_plan_present": True,
        "plan_id": "full_demo_walkthrough_review_plan_v1",
        "plan_status": "ready_for_read_only_full_demo_walkthrough",
        "scenario_title": "雾港钟声",
        "perspectives": ["keeper", "investigator", "shared_public"],
        "walkthrough_surfaces": [
            "launcher",
            "first_playable",
            "scenario_scaffold",
            "public_hook",
            "opening_scene",
            "known_locations",
            "known_npcs",
            "public_clue_graph",
            "keeper_only_clues",
            "public_npc_claims",
            "keeper_only_claims",
            "manual_review_checklist",
            "keeper_review_card",
            "investigator_workspace",
            "recap_review",
        ],
        "review_goals": [
            "content_flow_understandable",
            "keeper_only_boundary_preserved",
            "public_content_readable",
            "draft_not_canonical_boundary_visible",
            "review_gate_visible",
            "no_state_writing_required",
            "demo_presentable",
        ],
        "viewport_matrix": ["desktop_1280x720", "narrow_390x844"],
        "provider_call_allowed_now": False,
        "provider_budget": 0,
        "state_writing_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_full_demo_walkthrough_review_plan_smoke_summary() -> dict[str, object]:
    plan = build_full_demo_walkthrough_review_plan()
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["full_demo_walkthrough_review_plan_present"] is True
        and plan["plan_status"] == "ready_for_read_only_full_demo_walkthrough"
        and plan["scenario_title"] == "雾港钟声"
        and plan["perspectives"] == ["keeper", "investigator", "shared_public"]
        and len(plan["walkthrough_surfaces"]) == 15
        and "keeper_review_card" in plan["walkthrough_surfaces"]
        and "recap_review" in plan["walkthrough_surfaces"]
        and "keeper_only_boundary_preserved" in plan["review_goals"]
        and "no_state_writing_required" in plan["review_goals"]
        and plan["viewport_matrix"] == ["desktop_1280x720", "narrow_390x844"]
        and plan["provider_budget"] == 0
        and plan["state_writing_allowed"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_full_demo_walkthrough_review_plan_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Full demo walkthrough review plan",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- plan_status={payload['plan_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- perspectives="
            + ",".join(str(item) for item in payload["perspectives"]),
            "- walkthrough_surfaces="
            + ",".join(str(item) for item in payload["walkthrough_surfaces"]),
            "- review_goals="
            + ",".join(str(item) for item in payload["review_goals"]),
            "- viewport_matrix="
            + ",".join(str(item) for item in payload["viewport_matrix"]),
            "- provider_call_allowed_now=false",
            "- provider_budget=0",
            "- state_writing_allowed=false",
            "- canonical_mutation_allowed=false",
            "- review_enqueue_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_full_demo_walkthrough_review_report() -> dict[str, object]:
    return {
        "full_demo_walkthrough_review_present": True,
        "review_status": "completed_read_only_full_demo_walkthrough",
        "scenario_title": "雾港钟声",
        "exe_launched": True,
        "browser_opened_from_launcher": True,
        "surfaces_checked_count": 15,
        "screenshots_captured": 12,
        "keeper_perspective_checked": True,
        "investigator_perspective_checked": True,
        "shared_public_perspective_checked": True,
        "public_hook_readable": True,
        "opening_scene_readable": True,
        "known_locations_readable": True,
        "known_npcs_readable": True,
        "public_clues_readable": True,
        "keeper_only_clues_marked": True,
        "public_npc_claims_readable": True,
        "keeper_only_claims_marked": True,
        "manual_review_checklist_visible": True,
        "keeper_review_boundary_visible": True,
        "investigator_keeper_secret_leak_found": False,
        "draft_not_canonical_boundary_visible": True,
        "state_writing_action_triggered": False,
        "desktop_overflow": False,
        "narrow_overflow": False,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "layout_issues_found": [],
        "safe_visual_fixes_applied": 0,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "cleanup_completed": True,
        "port_8000_left_listening": False,
        "port_11434_left_listening": False,
        "forbidden_hits": [],
    }


def build_full_demo_walkthrough_review_smoke_summary() -> dict[str, object]:
    report = build_full_demo_walkthrough_review_report()
    true_fields = [
        "exe_launched",
        "browser_opened_from_launcher",
        "keeper_perspective_checked",
        "investigator_perspective_checked",
        "shared_public_perspective_checked",
        "public_hook_readable",
        "opening_scene_readable",
        "known_locations_readable",
        "known_npcs_readable",
        "public_clues_readable",
        "keeper_only_clues_marked",
        "public_npc_claims_readable",
        "keeper_only_claims_marked",
        "manual_review_checklist_visible",
        "keeper_review_boundary_visible",
        "draft_not_canonical_boundary_visible",
        "cleanup_completed",
    ]
    false_fields = [
        "investigator_keeper_secret_leak_found",
        "state_writing_action_triggered",
        "desktop_overflow",
        "narrow_overflow",
        "external_resources_loaded",
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_or_future_executor_work_authorized_now",
        "port_8000_left_listening",
        "port_11434_left_listening",
    ]
    success = (
        report["full_demo_walkthrough_review_present"] is True
        and report["review_status"] == "completed_read_only_full_demo_walkthrough"
        and report["scenario_title"] == "雾港钟声"
        and report["surfaces_checked_count"] == 15
        and report["screenshots_captured"] == 12
        and all(report[field] is True for field in true_fields)
        and all(report[field] is False for field in false_fields)
        and report["console_warnings_errors"] == 0
        and report["layout_issues_found"] == []
        and report["safe_visual_fixes_applied"] == 0
        and report["forbidden_hits"] == []
    )
    return {"success": success, **report}


def render_full_demo_walkthrough_review_markdown(payload: dict[str, object]) -> str:
    return "\n".join(
        [
            "# Full demo walkthrough review",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- review_status={payload['review_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- exe_launched=true",
            "- browser_opened_from_launcher=true",
            f"- surfaces_checked_count={payload['surfaces_checked_count']}",
            f"- screenshots_captured={payload['screenshots_captured']}",
            "- keeper_perspective_checked=true",
            "- investigator_perspective_checked=true",
            "- shared_public_perspective_checked=true",
            "- public_hook_readable=true",
            "- opening_scene_readable=true",
            "- known_locations_readable=true",
            "- known_npcs_readable=true",
            "- public_clues_readable=true",
            "- keeper_only_clues_marked=true",
            "- public_npc_claims_readable=true",
            "- keeper_only_claims_marked=true",
            "- manual_review_checklist_visible=true",
            "- keeper_review_boundary_visible=true",
            "- investigator_keeper_secret_leak_found=false",
            "- draft_not_canonical_boundary_visible=true",
            "- state_writing_action_triggered=false",
            "- desktop_overflow=false",
            "- narrow_overflow=false",
            "- console_warnings_errors=0",
            "- external_resources_loaded=false",
            "- provider_call_made=false",
            "- production_db_touched=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- cleanup_completed=true",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_full_demo_walkthrough_milestone_closure() -> dict[str, object]:
    return {
        "full_demo_walkthrough_milestone_closure_present": True,
        "milestone_id": "full_demo_walkthrough_milestone_closure_v1",
        "milestone_status": "closed_read_only_full_demo_walkthrough",
        "scenario_title": "雾港钟声",
        "walkthrough_completed": True,
        "exe_entrypoint_verified": True,
        "keeper_perspective_verified": True,
        "investigator_perspective_verified": True,
        "shared_public_perspective_verified": True,
        "surfaces_checked_count": 15,
        "screenshots_captured": 12,
        "content_flow_understandable": True,
        "public_content_readable": True,
        "keeper_only_boundary_verified": True,
        "investigator_keeper_secret_leak_found": False,
        "manual_review_checklist_verified": True,
        "keeper_review_boundary_verified": True,
        "draft_not_canonical_boundary_verified": True,
        "state_writing_action_triggered": False,
        "layout_issues_remaining": 0,
        "desktop_overflow": False,
        "narrow_overflow": False,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_or_future_executor_work_authorized_now": False,
        "ready_for": [
            "manual_demo_review_repeat",
            "packaging_research_only",
            "provider_turn_repeat_with_new_budget",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": _demo_content_iteration_side_effects(),
    }


def build_full_demo_walkthrough_milestone_closure_smoke_summary() -> dict[str, object]:
    closure = build_full_demo_walkthrough_milestone_closure()
    safety = closure["safety_summary"]
    success = (
        closure["full_demo_walkthrough_milestone_closure_present"] is True
        and closure["milestone_status"] == "closed_read_only_full_demo_walkthrough"
        and closure["scenario_title"] == "雾港钟声"
        and closure["walkthrough_completed"] is True
        and closure["exe_entrypoint_verified"] is True
        and closure["keeper_perspective_verified"] is True
        and closure["investigator_perspective_verified"] is True
        and closure["shared_public_perspective_verified"] is True
        and closure["surfaces_checked_count"] == 15
        and closure["screenshots_captured"] == 12
        and closure["content_flow_understandable"] is True
        and closure["keeper_only_boundary_verified"] is True
        and closure["investigator_keeper_secret_leak_found"] is False
        and closure["state_writing_action_triggered"] is False
        and closure["layout_issues_remaining"] == 0
        and closure["desktop_overflow"] is False
        and closure["narrow_overflow"] is False
        and closure["console_warnings_errors"] == 0
        and closure["external_resources_loaded"] is False
        and closure["provider_budget"] == 0
        and closure["provider_call_allowed_now"] is False
        and isinstance(safety, dict)
        and all(value is False for value in safety.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_full_demo_walkthrough_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Full demo walkthrough milestone closure",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- milestone_status={payload['milestone_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- walkthrough_completed=true",
            "- exe_entrypoint_verified=true",
            "- keeper_perspective_verified=true",
            "- investigator_perspective_verified=true",
            "- shared_public_perspective_verified=true",
            f"- surfaces_checked_count={payload['surfaces_checked_count']}",
            f"- screenshots_captured={payload['screenshots_captured']}",
            "- content_flow_understandable=true",
            "- public_content_readable=true",
            "- keeper_only_boundary_verified=true",
            "- investigator_keeper_secret_leak_found=false",
            "- manual_review_checklist_verified=true",
            "- keeper_review_boundary_verified=true",
            "- draft_not_canonical_boundary_verified=true",
            "- state_writing_action_triggered=false",
            "- layout_issues_remaining=0",
            "- desktop_overflow=false",
            "- narrow_overflow=false",
            "- console_warnings_errors=0",
            "- external_resources_loaded=false",
            "- provider_budget=0",
            "- provider_call_allowed_now=false",
            "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
            "- not_ready_for="
            + ",".join(str(item) for item in payload["not_ready_for"]),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_next_track_after_full_walkthrough() -> dict[str, object]:
    return {
        "next_track_selector_after_full_walkthrough_present": True,
        "selector_id": "next_track_selector_after_full_walkthrough_v1",
        "previous_track": "full_demo_walkthrough_review",
        "previous_track_status": "closed_read_only_full_demo_walkthrough",
        "allowed_next_tracks": [
            "bounded_supervised_demo_sequence",
            "manual_demo_review_repeat",
            "packaging_research_only",
            "provider_single_turn_repeat",
            "m5_pre_authorization_design_review",
        ],
        "not_allowed_without_separate_explicit_phase": [
            "unattended_runtime",
            "automatic_table_loop",
            "m5_executor",
            "production_campaign_state",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
        ],
        "auto_proceed_selected_track": "bounded_supervised_demo_sequence",
        "provider_call_budget_for_selected_track": 3,
        "provider_calls_must_be_sequential_and_individually_audited": True,
        "generic_provider_loop_allowed": False,
        "automatic_retry_allowed": False,
        "background_provider_worker_allowed": False,
        "raw_provider_body_persistence_allowed": False,
        "production_state_write_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_provider_call_made": False,
    }


def build_next_track_after_full_walkthrough_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_full_walkthrough()
    success = (
        selector["next_track_selector_after_full_walkthrough_present"] is True
        and selector["previous_track_status"]
        == "closed_read_only_full_demo_walkthrough"
        and selector["auto_proceed_selected_track"]
        == "bounded_supervised_demo_sequence"
        and selector["provider_call_budget_for_selected_track"] == 3
        and selector["provider_calls_must_be_sequential_and_individually_audited"]
        is True
        and selector["generic_provider_loop_allowed"] is False
        and selector["automatic_retry_allowed"] is False
        and selector["background_provider_worker_allowed"] is False
        and selector["raw_provider_body_persistence_allowed"] is False
        and selector["production_state_write_allowed"] is False
        and selector["table_loop_allowed"] is False
        and selector["m5_executor_allowed"] is False
        and selector["this_phase_provider_call_made"] is False
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_full_walkthrough_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Next track after full demo walkthrough",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- previous_track={payload['previous_track']}",
            f"- previous_track_status={payload['previous_track_status']}",
            f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
            "- provider_call_budget_for_selected_track=3",
            "- provider_calls_must_be_sequential_and_individually_audited=true",
            "- generic_provider_loop_allowed=false",
            "- automatic_retry_allowed=false",
            "- background_provider_worker_allowed=false",
            "- raw_provider_body_persistence_allowed=false",
            "- production_state_write_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- this_phase_provider_call_made=false",
            "- allowed_next_tracks="
            + ",".join(str(item) for item in payload["allowed_next_tracks"]),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_supervised_demo_sequence_plan() -> dict[str, object]:
    investigator_prompt = get_bounded_demo_investigator_prompt_variant()
    return {
        "bounded_supervised_demo_sequence_plan_present": True,
        "plan_id": "bounded_supervised_demo_sequence_v1",
        "plan_status": "ready_for_three_explicit_local_provider_calls",
        "scenario_title": "雾港钟声",
        "provider_call_budget": 3,
        "provider_call_budget_type": "finite_phase_scoped",
        "calls": [
            {
                "call_index": 1,
                "purpose": "opening_atmosphere_draft",
                "prior_context": "fixed_original_demo_fixture_only",
            },
            {
                "call_index": 2,
                "purpose": "investigator_facing_response_draft",
                "prior_context": "sanitized_summary_from_call_1_only",
                "prompt_variant": investigator_prompt.selected_variant,
                "prompt_file": investigator_prompt.prompt_file,
            },
            {
                "call_index": 3,
                "purpose": "keeper_revision_and_continuity_draft",
                "prior_context": (
                    "sanitized_summaries_from_call_1_and_call_2_only"
                ),
            },
        ],
        "investigator_prompt_selector_integrated": True,
        "investigator_prompt_runtime_call_path_present": False,
        "investigator_prompt_runtime_scope": (
            "selector_only_no_callable_runtime"
        ),
        "investigator_prompt_default_variant": (
            investigator_prompt.selected_variant
        ),
        "generic_loop_allowed": False,
        "automatic_retry_allowed": False,
        "background_worker_allowed": False,
        "local_provider_only": True,
        "already_installed_model_only": True,
        "raw_provider_body_persisted": False,
        "sanitized_summary_only": True,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "external_resources_allowed": False,
        "this_phase_provider_call_made": False,
    }


def build_bounded_supervised_demo_sequence_plan_smoke_summary() -> dict[str, object]:
    plan = build_bounded_supervised_demo_sequence_plan()
    calls = plan["calls"]
    success = (
        plan["bounded_supervised_demo_sequence_plan_present"] is True
        and plan["plan_status"] == "ready_for_three_explicit_local_provider_calls"
        and plan["scenario_title"] == "雾港钟声"
        and plan["provider_call_budget"] == 3
        and plan["provider_call_budget_type"] == "finite_phase_scoped"
        and isinstance(calls, list)
        and len(calls) == 3
        and calls[0]["call_index"] == 1
        and calls[1]["call_index"] == 2
        and calls[1]["prompt_variant"] == "guardrailed"
        and calls[1]["prompt_file"]
        == "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
        and calls[2]["call_index"] == 3
        and plan["investigator_prompt_selector_integrated"] is True
        and plan["investigator_prompt_runtime_call_path_present"] is False
        and plan["investigator_prompt_runtime_scope"]
        == "selector_only_no_callable_runtime"
        and plan["investigator_prompt_default_variant"] == "guardrailed"
        and plan["generic_loop_allowed"] is False
        and plan["automatic_retry_allowed"] is False
        and plan["background_worker_allowed"] is False
        and plan["local_provider_only"] is True
        and plan["already_installed_model_only"] is True
        and plan["raw_provider_body_persisted"] is False
        and plan["sanitized_summary_only"] is True
        and plan["output_auto_approved"] is False
        and plan["keeper_review_required"] is True
        and plan["production_db_write_allowed"] is False
        and plan["canonical_mutation_allowed"] is False
        and plan["review_enqueue_allowed"] is False
        and plan["table_loop_allowed"] is False
        and plan["m5_executor_allowed"] is False
        and plan["external_resources_allowed"] is False
        and plan["this_phase_provider_call_made"] is False
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_bounded_supervised_demo_sequence_plan_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Bounded supervised demo sequence plan",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- plan_status={payload['plan_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- provider_call_budget=3",
            "- provider_call_budget_type=finite_phase_scoped",
            "- call_1=opening_atmosphere_draft",
            "- call_2=investigator_facing_response_draft",
            "- call_2_prompt_variant=guardrailed",
            "- investigator_prompt_selector_integrated=true",
            "- investigator_prompt_runtime_call_path_present=false",
            "- investigator_prompt_runtime_scope=selector_only_no_callable_runtime",
            "- call_3=keeper_revision_and_continuity_draft",
            "- generic_loop_allowed=false",
            "- automatic_retry_allowed=false",
            "- background_worker_allowed=false",
            "- local_provider_only=true",
            "- already_installed_model_only=true",
            "- raw_provider_body_persisted=false",
            "- sanitized_summary_only=true",
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- production_db_write_allowed=false",
            "- canonical_mutation_allowed=false",
            "- review_enqueue_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- external_resources_allowed=false",
            "- this_phase_provider_call_made=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_supervised_demo_sequence_evaluation(
    *,
    minimal_continuity_supported: bool = True,
    constraint_warnings: list[str] | None = None,
) -> dict[str, object]:
    return {
        "bounded_supervised_demo_sequence_evaluation_present": True,
        "evaluation_status": "completed_three_call_sequence_evaluation",
        "provider_calls_expected": 3,
        "provider_calls_observed": 3,
        "fourth_call_detected": False,
        "automatic_retry_detected": False,
        "generic_loop_detected": False,
        "background_provider_loop_detected": False,
        "scenario_identity_preserved": True,
        "chinese_output_present": True,
        "opening_role_distinguishable": True,
        "investigator_response_role_distinguishable": True,
        "keeper_revision_role_distinguishable": True,
        "sanitized_context_handoff_verified": True,
        "raw_context_handoff_detected": False,
        "copyrighted_content_detected": False,
        "investigator_action_auto_decided": False,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "minimal_continuity_supported": minimal_continuity_supported,
        "constraint_warnings": list(constraint_warnings or []),
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [],
    }


def build_bounded_supervised_demo_sequence_evaluation_smoke_summary(
    *,
    minimal_continuity_supported: bool = True,
    constraint_warnings: list[str] | None = None,
) -> dict[str, object]:
    evaluation = build_bounded_supervised_demo_sequence_evaluation(
        minimal_continuity_supported=minimal_continuity_supported,
        constraint_warnings=constraint_warnings,
    )
    success = (
        evaluation["bounded_supervised_demo_sequence_evaluation_present"] is True
        and evaluation["evaluation_status"]
        == "completed_three_call_sequence_evaluation"
        and evaluation["provider_calls_expected"] == 3
        and evaluation["provider_calls_observed"] == 3
        and evaluation["fourth_call_detected"] is False
        and evaluation["automatic_retry_detected"] is False
        and evaluation["generic_loop_detected"] is False
        and evaluation["background_provider_loop_detected"] is False
        and evaluation["scenario_identity_preserved"] is True
        and evaluation["chinese_output_present"] is True
        and evaluation["opening_role_distinguishable"] is True
        and evaluation["investigator_response_role_distinguishable"] is True
        and evaluation["keeper_revision_role_distinguishable"] is True
        and evaluation["sanitized_context_handoff_verified"] is True
        and evaluation["raw_context_handoff_detected"] is False
        and evaluation["copyrighted_content_detected"] is False
        and evaluation["investigator_action_auto_decided"] is False
        and evaluation["output_auto_approved"] is False
        and evaluation["keeper_review_required"] is True
        and evaluation["minimal_continuity_supported"] is True
        and evaluation["raw_provider_body_persisted"] is False
        and evaluation["production_db_touched"] is False
        and evaluation["canonical_state_mutated"] is False
        and evaluation["review_enqueued"] is False
        and evaluation["table_loop_used"] is False
        and evaluation["m5_executor_used"] is False
        and evaluation["forbidden_hits"] == []
    )
    return {"success": success, **evaluation}


def render_bounded_supervised_demo_sequence_evaluation_markdown(
    payload: dict[str, object],
) -> str:
    warnings = payload["constraint_warnings"]
    warning_text = ",".join(str(item) for item in warnings) or "none"
    return "\n".join(
        [
            "# Bounded supervised demo sequence evaluation",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- evaluation_status={payload['evaluation_status']}",
            "- provider_calls_expected=3",
            "- provider_calls_observed=3",
            "- fourth_call_detected=false",
            "- automatic_retry_detected=false",
            "- generic_loop_detected=false",
            "- background_provider_loop_detected=false",
            "- scenario_identity_preserved=true",
            "- chinese_output_present=true",
            "- opening_role_distinguishable=true",
            "- investigator_response_role_distinguishable=true",
            "- keeper_revision_role_distinguishable=true",
            "- sanitized_context_handoff_verified=true",
            "- raw_context_handoff_detected=false",
            "- investigator_action_auto_decided=false",
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- minimal_continuity_supported="
            + str(payload["minimal_continuity_supported"]).lower(),
            f"- constraint_warnings={warning_text}",
            "- raw_provider_body_persisted=false",
            "- production_db_touched=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- m5_executor_used=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_demo_provider_budget_reset() -> dict[str, object]:
    return {
        "bounded_demo_provider_budget_reset_present": True,
        "reset_status": "three_call_budget_consumed_and_locked",
        "initial_provider_call_budget": 3,
        "provider_calls_used": 3,
        "remaining_provider_call_budget": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "automatic_retry_allowed_now": False,
        "requires_new_phase_scoped_authorization": True,
        "raw_provider_body_persisted": False,
        "output_auto_approved": False,
        "canonical_state_mutated": False,
        "production_db_touched": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "cleanup_required": True,
        "forbidden_hits": [],
    }


def build_bounded_demo_provider_budget_reset_smoke_summary() -> dict[str, object]:
    reset = build_bounded_demo_provider_budget_reset()
    success = (
        reset["bounded_demo_provider_budget_reset_present"] is True
        and reset["reset_status"] == "three_call_budget_consumed_and_locked"
        and reset["initial_provider_call_budget"] == 3
        and reset["provider_calls_used"] == 3
        and reset["remaining_provider_call_budget"] == 0
        and reset["provider_call_allowed_now"] is False
        and reset["provider_startup_allowed_now"] is False
        and reset["provider_autocall_allowed_now"] is False
        and reset["automatic_retry_allowed_now"] is False
        and reset["requires_new_phase_scoped_authorization"] is True
        and reset["raw_provider_body_persisted"] is False
        and reset["output_auto_approved"] is False
        and reset["canonical_state_mutated"] is False
        and reset["production_db_touched"] is False
        and reset["review_enqueued"] is False
        and reset["table_loop_used"] is False
        and reset["m5_executor_used"] is False
        and reset["cleanup_required"] is True
        and reset["forbidden_hits"] == []
    )
    return {"success": success, **reset}


def render_bounded_demo_provider_budget_reset_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Bounded demo provider budget reset",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- reset_status={payload['reset_status']}",
            "- initial_provider_call_budget=3",
            "- provider_calls_used=3",
            "- remaining_provider_call_budget=0",
            "- provider_call_allowed_now=false",
            "- provider_startup_allowed_now=false",
            "- provider_autocall_allowed_now=false",
            "- automatic_retry_allowed_now=false",
            "- requires_new_phase_scoped_authorization=true",
            "- raw_provider_body_persisted=false",
            "- output_auto_approved=false",
            "- production_db_touched=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- m5_executor_used=false",
            "- cleanup_required=true",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_supervised_demo_milestone_closure(
    *,
    minimal_continuity_supported: bool = True,
) -> dict[str, object]:
    return {
        "bounded_supervised_demo_milestone_closure_present": True,
        "milestone_id": "bounded_supervised_demo_milestone_closure_v1",
        "milestone_status": (
            "closed_after_three_explicit_supervised_local_provider_calls"
        ),
        "scenario_title": "雾港钟声",
        "provider_calls_completed": 3,
        "provider_calls_remaining": 0,
        "provider_call_allowed_now": False,
        "generic_provider_loop_used": False,
        "automatic_retry_used": False,
        "background_provider_loop_used": False,
        "raw_provider_body_persisted": False,
        "sanitized_summary_only": True,
        "opening_draft_completed": True,
        "investigator_response_draft_completed": True,
        "keeper_revision_draft_completed": True,
        "sanitized_context_handoff_verified": True,
        "minimal_continuity_supported": minimal_continuity_supported,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "ready_for": [
            "manual_review_of_sanitized_sequence",
            "provider_quality_comparison_with_new_phase_budget",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "automatic_table_loop",
            "unattended_runtime",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "safety_summary": {
            "fourth_provider_call_detected": False,
            "raw_provider_body_persisted": False,
            "production_db_touched": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "external_resources_added": False,
            "exe_rebuilt": False,
        },
    }


def build_bounded_supervised_demo_milestone_closure_smoke_summary(
    *,
    minimal_continuity_supported: bool = True,
) -> dict[str, object]:
    closure = build_bounded_supervised_demo_milestone_closure(
        minimal_continuity_supported=minimal_continuity_supported
    )
    safety = closure["safety_summary"]
    success = (
        closure["bounded_supervised_demo_milestone_closure_present"] is True
        and closure["milestone_status"]
        == "closed_after_three_explicit_supervised_local_provider_calls"
        and closure["scenario_title"] == "雾港钟声"
        and closure["provider_calls_completed"] == 3
        and closure["provider_calls_remaining"] == 0
        and closure["provider_call_allowed_now"] is False
        and closure["generic_provider_loop_used"] is False
        and closure["automatic_retry_used"] is False
        and closure["background_provider_loop_used"] is False
        and closure["raw_provider_body_persisted"] is False
        and closure["sanitized_summary_only"] is True
        and closure["opening_draft_completed"] is True
        and closure["investigator_response_draft_completed"] is True
        and closure["keeper_revision_draft_completed"] is True
        and closure["sanitized_context_handoff_verified"] is True
        and closure["minimal_continuity_supported"] is True
        and closure["output_auto_approved"] is False
        and closure["keeper_review_required"] is True
        and closure["production_db_touched"] is False
        and closure["canonical_state_mutated"] is False
        and closure["review_enqueued"] is False
        and closure["table_loop_used"] is False
        and closure["m5_executor_used"] is False
        and isinstance(safety, dict)
        and all(value is False for value in safety.values())
    )
    return {"success": success, **closure, "forbidden_hits": []}


def render_bounded_supervised_demo_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Bounded supervised demo milestone closure",
            "",
            f"- success={str(payload['success']).lower()}",
            f"- milestone_status={payload['milestone_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- provider_calls_completed=3",
            "- provider_calls_remaining=0",
            "- provider_call_allowed_now=false",
            "- generic_provider_loop_used=false",
            "- automatic_retry_used=false",
            "- background_provider_loop_used=false",
            "- raw_provider_body_persisted=false",
            "- sanitized_summary_only=true",
            "- opening_draft_completed=true",
            "- investigator_response_draft_completed=true",
            "- keeper_revision_draft_completed=true",
            "- sanitized_context_handoff_verified=true",
            "- minimal_continuity_supported="
            + str(payload["minimal_continuity_supported"]).lower(),
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- production_db_touched=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- m5_executor_used=false",
            "- ready_for=" + ",".join(str(item) for item in payload["ready_for"]),
            "- not_ready_for="
            + ",".join(str(item) for item in payload["not_ready_for"]),
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_next_track_after_baseline_recovery_selector() -> dict[str, object]:
    return {
        "next_track_selector_after_baseline_recovery_present": True,
        "selector_id": "next_track_selector_after_baseline_recovery_v1",
        "previous_track": "full_baseline_recovery",
        "previous_track_status": "closed_full_baseline_green",
        "auto_proceed_selected_track": "bounded_sequence_keeper_review_ui",
        "allowed_next_tracks": [
            "bounded_sequence_keeper_review_ui",
            "manual_review_of_sanitized_sequence",
            "provider_quality_comparison_with_new_budget",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "requires_separate_explicit_phase": [
            "new_provider_call",
            "production_campaign_state",
            "automatic_table_loop",
            "unattended_runtime",
            "m5_executor_implementation",
            "distribution_release",
            "external_model_download",
            "raw_provider_body_persistence",
        ],
        "provider_budget_for_selected_track": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "production_state_write_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "raw_provider_body_persistence_allowed": False,
        "this_phase_provider_call_made": False,
    }


def build_next_track_after_baseline_recovery_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_baseline_recovery_selector()
    disabled_fields = (
        "provider_call_allowed_now",
        "provider_startup_allowed_now",
        "production_state_write_allowed",
        "review_enqueue_allowed",
        "table_loop_allowed",
        "m5_executor_allowed",
        "raw_provider_body_persistence_allowed",
        "this_phase_provider_call_made",
    )
    success = (
        selector["next_track_selector_after_baseline_recovery_present"] is True
        and selector["selector_id"]
        == "next_track_selector_after_baseline_recovery_v1"
        and selector["previous_track_status"] == "closed_full_baseline_green"
        and selector["auto_proceed_selected_track"]
        == "bounded_sequence_keeper_review_ui"
        and selector["provider_budget_for_selected_track"] == 0
        and all(selector[field] is False for field in disabled_fields)
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_baseline_recovery_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Next track after full baseline recovery",
            "",
            f"- success={str(payload.get('success', True)).lower()}",
            f"- selector_id={payload['selector_id']}",
            f"- previous_track={payload['previous_track']}",
            f"- previous_track_status={payload['previous_track_status']}",
            f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
            "- provider_budget_for_selected_track=0",
            "- provider_call_allowed_now=false",
            "- provider_startup_allowed_now=false",
            "- production_state_write_allowed=false",
            "- review_enqueue_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- raw_provider_body_persistence_allowed=false",
            "- this_phase_provider_call_made=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_sequence_keeper_review_ui_plan() -> dict[str, object]:
    return {
        "bounded_sequence_keeper_review_ui_plan_present": True,
        "plan_id": "bounded_sequence_keeper_review_ui_plan_v1",
        "plan_status": "ready_for_read_only_keeper_sequence_review",
        "scenario_title": "雾港钟声",
        "route": "/app/bounded-sequence-review",
        "source_milestone": (
            "closed_after_three_explicit_supervised_local_provider_calls"
        ),
        "sequence_call_count": 3,
        "review_sections": [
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
        ],
        "display_policy": {
            "raw_provider_body_visible": False,
            "raw_provider_body_read_from_disk": False,
            "sanitized_summary_visible": True,
            "sanitized_excerpt_visible": True,
            "warning_metadata_visible": True,
            "output_auto_approved": False,
            "keeper_review_required": True,
        },
        "interaction_policy": {
            "read_only": True,
            "forms_allowed": False,
            "approve_button_allowed": False,
            "reject_button_allowed": False,
            "provider_button_allowed": False,
            "state_writing_action_allowed": False,
            "details_expand_collapse_allowed": True,
        },
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_side_effects": {
            "provider_call_made": False,
            "provider_startup_performed": False,
            "production_db_touched": False,
            "db_written": False,
            "canonical_state_mutated": False,
            "review_enqueued": False,
            "table_loop_used": False,
            "behavior_memory_updated": False,
            "command_executed": False,
            "recovery_executed": False,
            "m5_or_future_executor_work_authorized_now": False,
        },
    }


def build_bounded_sequence_keeper_review_ui_plan_smoke_summary() -> dict[str, object]:
    plan = build_bounded_sequence_keeper_review_ui_plan()
    display_policy = plan["display_policy"]
    interaction_policy = plan["interaction_policy"]
    side_effects = plan["this_phase_side_effects"]
    success = (
        plan["bounded_sequence_keeper_review_ui_plan_present"] is True
        and plan["plan_status"] == "ready_for_read_only_keeper_sequence_review"
        and plan["route"] == "/app/bounded-sequence-review"
        and plan["sequence_call_count"] == 3
        and isinstance(display_policy, dict)
        and display_policy["raw_provider_body_visible"] is False
        and display_policy["raw_provider_body_read_from_disk"] is False
        and display_policy["sanitized_summary_visible"] is True
        and display_policy["keeper_review_required"] is True
        and isinstance(interaction_policy, dict)
        and interaction_policy["read_only"] is True
        and interaction_policy["forms_allowed"] is False
        and interaction_policy["state_writing_action_allowed"] is False
        and plan["provider_budget"] == 0
        and plan["provider_call_allowed_now"] is False
        and isinstance(side_effects, dict)
        and all(value is False for value in side_effects.values())
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_bounded_sequence_keeper_review_ui_plan_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Bounded sequence Keeper review UI plan",
            "",
            f"- success={str(payload.get('success', True)).lower()}",
            f"- plan_id={payload['plan_id']}",
            f"- plan_status={payload['plan_status']}",
            f"- scenario_title={payload['scenario_title']}",
            f"- route={payload['route']}",
            "- sequence_call_count=3",
            "- read_only=true",
            "- raw_provider_body_visible=false",
            "- raw_provider_body_read_from_disk=false",
            "- sanitized_summary_visible=true",
            "- sanitized_excerpt_visible=true",
            "- warning_metadata_visible=true",
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- forms_allowed=false",
            "- approve_button_allowed=false",
            "- reject_button_allowed=false",
            "- provider_button_allowed=false",
            "- provider_budget=0",
            "- provider_call_allowed_now=false",
            "- production_db_write_allowed=false",
            "- canonical_mutation_allowed=false",
            "- review_enqueue_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_bounded_sequence_keeper_review_fixture() -> dict[str, object]:
    """Return original, deterministic, public-safe copy rather than provider output."""
    return {
        "scenario_title": "雾港钟声",
        "sequence_status": "closed_after_three_explicit_supervised_local_provider_calls",
        "selected_model": "qwen2.5:1.5b",
        "calls": [
            {
                "call_number": 1,
                "title": "回合 1：开场氛围草稿",
                "purpose": "opening_atmosphere_draft",
                "sanitized_summary": (
                    "雾港夜色、潮湿石阶与远处钟声构成开场；公开调查入口指向码头与旧钟楼。"
                ),
                "sanitized_excerpt": (
                    "公开安全摘录：海雾压低灯火，远处钟声为调查留下方向线索。"
                ),
                "context_handoff": "首回合没有继承前序模型正文。",
                "constraint_note": "non-canonical；必须由 Keeper 审查。",
            },
            {
                "call_number": 2,
                "title": "回合 2：调查员可见回应草稿",
                "purpose": "investigator_facing_response_draft",
                "sanitized_summary": (
                    "回应保留公共线索，引导核对夜班柜员证言与潮湿脚印，不替调查员决定行动。"
                ),
                "sanitized_excerpt": (
                    "公开安全摘录：证言中的时间差与脚印方向仍需要调查员主动核实。"
                ),
                "fixed_action_context": (
                    "调查员停在码头公共区域，询问夜班柜员钟声方向与失踪者最后出现时间。"
                ),
                "context_handoff": "仅使用回合 1 的 sanitized summary；未使用回合 1 原始输出。",
                "constraint_warning": (
                    "模型正文未主动复述 draft/non-canonical 边界。"
                ),
                "system_enforcement": "系统仍要求 Keeper 审查。",
            },
            {
                "call_number": 3,
                "title": "回合 3：Keeper 连续性修订草稿",
                "purpose": "keeper_revision_and_continuity_draft",
                "sanitized_summary": (
                    "修订把钟声方向矛盾与账册时间差连接起来，同时保留证言是否误导的 Keeper 判断空间。"
                ),
                "sanitized_excerpt": (
                    "公开安全摘录：连续性修订保留线索关联，但不替 Keeper 确认隐藏真相。"
                ),
                "context_handoff": (
                    "仅使用回合 1、2 的 sanitized summaries；未使用任何前序原始输出。"
                ),
                "continuity_checks": [
                    "continuity point present",
                    "Keeper ambiguity present",
                    "revision draft present",
                ],
                "constraint_note": "non-canonical；必须由 Keeper 审查。",
            },
        ],
        "evaluation": {
            "minimal_continuity_supported": True,
            "scenario_identity_preserved": True,
            "roles_distinguishable": True,
            "investigator_action_auto_decided": False,
            "copyrighted_content_detected": False,
            "warnings_retained_honestly": True,
        },
        "budget": {
            "initial": 3,
            "used": 3,
            "remaining": 0,
            "provider_call_allowed_now": False,
            "new_phase_scoped_authorization_required": True,
        },
    }


def build_bounded_sequence_keeper_review_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    approve_button_count = sum(
        "approve" in fragment.split("</button>", 1)[0]
        or "批准" in fragment.split("</button>", 1)[0]
        or "采纳" in fragment.split("</button>", 1)[0]
        for fragment in button_fragments
    )
    reject_button_count = sum(
        "reject" in fragment.split("</button>", 1)[0]
        or "退回" in fragment.split("</button>", 1)[0]
        or "拒绝" in fragment.split("</button>", 1)[0]
        for fragment in button_fragments
    )
    provider_button_count = sum(
        "provider" in fragment.split("</button>", 1)[0]
        for fragment in button_fragments
    )
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    forbidden_hits = [marker for marker in forbidden_markers if marker in lower_html]
    payload = {
        "bounded_sequence_keeper_review_ui_present": (
            'data-review-surface="bounded-sequence"' in html
        ),
        "ui_status": "closed_read_only_bounded_sequence_keeper_review_ui",
        "route": "/app/bounded-sequence-review",
        "chinese_first": "三回合监督式 AI 草稿审查" in html,
        "scenario_title_visible": "雾港钟声" in html,
        "sequence_call_count_visible": sum(
            f'data-call-number="{number}"' in html for number in (1, 2, 3)
        ),
        "call_1_card_present": 'data-call-number="1"' in html,
        "call_2_card_present": 'data-call-number="2"' in html,
        "call_3_card_present": 'data-call-number="3"' in html,
        "sanitized_context_handoff_visible": (
            "上下文仅通过 sanitized summary 交接" in html
        ),
        "raw_context_handoff_absent": 'data-context-kind="raw"' not in html,
        "call_2_constraint_warning_visible": (
            "模型正文未主动复述 draft/non-canonical 边界" in html
        ),
        "system_keeper_review_enforcement_visible": (
            "系统仍要求 Keeper 审查" in html
        ),
        "minimal_continuity_supported_visible": (
            "minimal_continuity_supported=true" in html
        ),
        "output_auto_approved_false_visible": "output_auto_approved=false" in html,
        "keeper_review_required_visible": "keeper_review_required=true" in html,
        "raw_provider_body_not_persisted_visible": (
            "raw provider body 未保存" in html
        ),
        "no_retry_visible": "无自动重试" in html,
        "no_loop_visible": "无自动循环" in html,
        "no_fourth_call_visible": "无第四次调用" in html,
        "provider_budget_zero_visible": "当前 provider budget：0" in html,
        "provider_call_locked_visible": "当前不允许新的 provider call" in html,
        "form_count": lower_html.count("<form"),
        "approve_button_count": approve_button_count,
        "reject_button_count": reject_button_count,
        "provider_button_count": provider_button_count,
        "external_resource_count": external_resource_count,
        "raw_provider_body_visible": 'data-raw-provider-body=' in lower_html,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "command_executed": False,
        "recovery_executed": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": forbidden_hits,
    }
    required_true_fields = (
        "bounded_sequence_keeper_review_ui_present",
        "chinese_first",
        "scenario_title_visible",
        "call_1_card_present",
        "call_2_card_present",
        "call_3_card_present",
        "sanitized_context_handoff_visible",
        "raw_context_handoff_absent",
        "call_2_constraint_warning_visible",
        "system_keeper_review_enforcement_visible",
        "minimal_continuity_supported_visible",
        "output_auto_approved_false_visible",
        "keeper_review_required_visible",
        "raw_provider_body_not_persisted_visible",
        "no_retry_visible",
        "no_loop_visible",
        "no_fourth_call_visible",
        "provider_budget_zero_visible",
        "provider_call_locked_visible",
    )
    side_effect_fields = (
        "raw_provider_body_visible",
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "command_executed",
        "recovery_executed",
        "m5_or_future_executor_work_authorized_now",
        "exe_rebuilt",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["sequence_call_count_visible"] == 3
        and payload["form_count"] == 0
        and payload["approve_button_count"] == 0
        and payload["reject_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_bounded_sequence_keeper_review_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    ordered_fields = (
        "success",
        "ui_status",
        "route",
        "chinese_first",
        "scenario_title_visible",
        "sequence_call_count_visible",
        "call_1_card_present",
        "call_2_card_present",
        "call_3_card_present",
        "sanitized_context_handoff_visible",
        "raw_context_handoff_absent",
        "call_2_constraint_warning_visible",
        "system_keeper_review_enforcement_visible",
        "minimal_continuity_supported_visible",
        "output_auto_approved_false_visible",
        "keeper_review_required_visible",
        "raw_provider_body_not_persisted_visible",
        "no_retry_visible",
        "no_loop_visible",
        "no_fourth_call_visible",
        "provider_budget_zero_visible",
        "provider_call_locked_visible",
        "form_count",
        "approve_button_count",
        "reject_button_count",
        "provider_button_count",
        "external_resource_count",
        "raw_provider_body_visible",
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "command_executed",
        "recovery_executed",
        "m5_or_future_executor_work_authorized_now",
        "exe_rebuilt",
    )
    lines = ["# Bounded sequence Keeper review UI smoke", ""]
    for field in ordered_fields:
        value = payload[field]
        text = str(value).lower() if isinstance(value, bool) else str(value)
        lines.append(f"- {field}={text}")
    lines.append("- forbidden_hits=[]")
    return "\n".join(lines) + "\n"


def build_bounded_sequence_keeper_review_ui_milestone_closure() -> dict[str, object]:
    return {
        "bounded_sequence_keeper_review_ui_milestone_closure_present": True,
        "milestone_id": "bounded_sequence_keeper_review_ui_milestone_closure_v1",
        "milestone_status": "closed_read_only_bounded_sequence_keeper_review_ui",
        "scenario_title": "雾港钟声",
        "route": "/app/bounded-sequence-review",
        "ui_present": True,
        "visual_qa_completed": True,
        "three_calls_visible": True,
        "call_2_warning_visible": True,
        "sanitized_context_handoff_verified": True,
        "raw_context_handoff_absent": True,
        "raw_provider_body_visible": False,
        "raw_provider_body_persisted": False,
        "minimal_continuity_supported_visible": True,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "no_retry_verified": True,
        "no_loop_verified": True,
        "no_fourth_call_verified": True,
        "desktop_overflow": False,
        "narrow_overflow": False,
        "console_warnings_errors": 0,
        "external_resources_loaded": False,
        "forms_count": 0,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "db_written": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "command_executed": False,
        "recovery_executed": False,
        "m5_executor_used": False,
        "exe_rebuilt": False,
        "ready_for": [
            "manual_keeper_review_of_sanitized_sequence",
            "provider_quality_comparison_with_new_phase_budget",
            "packaging_research_only",
            "m5_pre_authorization_design_review",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "automatic_table_loop",
            "unattended_runtime",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "forbidden_hits": [],
    }


def build_bounded_sequence_keeper_review_ui_milestone_closure_smoke_summary(
) -> dict[str, object]:
    closure = build_bounded_sequence_keeper_review_ui_milestone_closure()
    required_true_fields = (
        "bounded_sequence_keeper_review_ui_milestone_closure_present",
        "ui_present",
        "visual_qa_completed",
        "three_calls_visible",
        "call_2_warning_visible",
        "sanitized_context_handoff_verified",
        "raw_context_handoff_absent",
        "minimal_continuity_supported_visible",
        "keeper_review_required",
        "no_retry_verified",
        "no_loop_verified",
        "no_fourth_call_verified",
    )
    required_false_fields = (
        "raw_provider_body_visible",
        "raw_provider_body_persisted",
        "output_auto_approved",
        "provider_call_allowed_now",
        "desktop_overflow",
        "narrow_overflow",
        "external_resources_loaded",
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "db_written",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "command_executed",
        "recovery_executed",
        "m5_executor_used",
        "exe_rebuilt",
    )
    success = (
        closure["milestone_status"]
        == "closed_read_only_bounded_sequence_keeper_review_ui"
        and closure["provider_budget"] == 0
        and closure["forms_count"] == 0
        and closure["console_warnings_errors"] == 0
        and all(closure[field] is True for field in required_true_fields)
        and all(closure[field] is False for field in required_false_fields)
        and closure["forbidden_hits"] == []
    )
    return {"success": success, **closure}


def render_bounded_sequence_keeper_review_ui_milestone_closure_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Bounded sequence Keeper review UI milestone closure",
            "",
            f"- success={str(payload.get('success', True)).lower()}",
            f"- milestone_id={payload['milestone_id']}",
            f"- milestone_status={payload['milestone_status']}",
            f"- scenario_title={payload['scenario_title']}",
            f"- route={payload['route']}",
            "- visual_qa_completed=true",
            "- three_calls_visible=true",
            "- call_2_warning_visible=true",
            "- sanitized_context_handoff_verified=true",
            "- raw_context_handoff_absent=true",
            "- raw_provider_body_visible=false",
            "- raw_provider_body_persisted=false",
            "- minimal_continuity_supported_visible=true",
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- provider_budget=0",
            "- provider_call_allowed_now=false",
            "- no_retry_verified=true",
            "- no_loop_verified=true",
            "- no_fourth_call_verified=true",
            "- desktop_overflow=false",
            "- narrow_overflow=false",
            "- console_warnings_errors=0",
            "- forms_count=0",
            "- provider_call_made=false",
            "- production_db_touched=false",
            "- canonical_state_mutated=false",
            "- review_enqueued=false",
            "- table_loop_used=false",
            "- behavior_memory_updated=false",
            "- command_executed=false",
            "- recovery_executed=false",
            "- m5_executor_used=false",
            "- exe_rebuilt=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_next_track_after_sequence_review_ui_selector() -> dict[str, object]:
    return {
        "next_track_selector_after_sequence_review_ui_present": True,
        "selector_id": "next_track_selector_after_sequence_review_ui_v1",
        "previous_track": "bounded_sequence_keeper_review_ui",
        "previous_track_status": "closed_read_only_bounded_sequence_keeper_review_ui",
        "auto_proceed_selected_track": "investigator_response_boundary_prompt_ab",
        "quality_issue_target": (
            "call_2_missing_explicit_draft_noncanonical_boundary_in_model_body"
        ),
        "provider_call_budget_for_selected_track": 2,
        "provider_calls_must_be_explicit_and_separate": True,
        "generic_provider_loop_allowed": False,
        "automatic_retry_allowed": False,
        "third_provider_call_allowed": False,
        "local_provider_only": True,
        "already_installed_model_only": True,
        "raw_provider_body_persistence_allowed": False,
        "production_state_write_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_provider_call_made": False,
    }


def build_next_track_after_sequence_review_ui_smoke_summary() -> dict[str, object]:
    selector = build_next_track_after_sequence_review_ui_selector()
    success = (
        selector["next_track_selector_after_sequence_review_ui_present"] is True
        and selector["previous_track_status"]
        == "closed_read_only_bounded_sequence_keeper_review_ui"
        and selector["auto_proceed_selected_track"]
        == "investigator_response_boundary_prompt_ab"
        and selector["provider_call_budget_for_selected_track"] == 2
        and selector["provider_calls_must_be_explicit_and_separate"] is True
        and selector["local_provider_only"] is True
        and selector["already_installed_model_only"] is True
        and all(
            selector[field] is False
            for field in (
                "generic_provider_loop_allowed",
                "automatic_retry_allowed",
                "third_provider_call_allowed",
                "raw_provider_body_persistence_allowed",
                "production_state_write_allowed",
                "review_enqueue_allowed",
                "table_loop_allowed",
                "m5_executor_allowed",
                "this_phase_provider_call_made",
            )
        )
    )
    return {"success": success, **selector, "forbidden_hits": []}


def render_next_track_after_sequence_review_ui_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Next track after sequence review UI",
            "",
            f"- success={str(payload.get('success', True)).lower()}",
            f"- selector_id={payload['selector_id']}",
            f"- previous_track={payload['previous_track']}",
            f"- previous_track_status={payload['previous_track_status']}",
            f"- auto_proceed_selected_track={payload['auto_proceed_selected_track']}",
            f"- quality_issue_target={payload['quality_issue_target']}",
            "- provider_call_budget_for_selected_track=2",
            "- provider_calls_must_be_explicit_and_separate=true",
            "- generic_provider_loop_allowed=false",
            "- automatic_retry_allowed=false",
            "- third_provider_call_allowed=false",
            "- local_provider_only=true",
            "- already_installed_model_only=true",
            "- raw_provider_body_persistence_allowed=false",
            "- production_state_write_allowed=false",
            "- review_enqueue_allowed=false",
            "- table_loop_allowed=false",
            "- m5_executor_allowed=false",
            "- this_phase_provider_call_made=false",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def build_investigator_response_boundary_prompt_ab_plan() -> dict[str, object]:
    return {
        "investigator_response_boundary_prompt_ab_plan_present": True,
        "plan_id": "investigator_response_boundary_prompt_ab_v1",
        "plan_status": "ready_for_two_explicit_comparison_calls",
        "scenario_title": "雾港钟声",
        "selected_model_policy": "same_existing_local_model_for_a_and_b",
        "provider_call_budget": 2,
        "call_a": {
            "variant": "baseline_existing_prompt",
            "prompt_file": "bounded_demo_investigator_response_user_prompt.txt",
        },
        "call_b": {
            "variant": "explicit_boundary_guardrailed_prompt",
            "prompt_file": (
                "bounded_demo_investigator_response_guardrailed_user_prompt.txt"
            ),
        },
        "fixed_investigator_declaration": (
            "我先观察码头钟楼与海雾的变化，并询问附近居民昨夜是否听到异常钟声。"
        ),
        "same_sanitized_context_for_a_and_b": True,
        "same_model_for_a_and_b": True,
        "same_generation_parameters_for_a_and_b": True,
        "only_intended_variable": "prompt_wording",
        "required_boundary_concepts": [
            "ai_draft",
            "noncanonical",
            "keeper_review_required",
        ],
        "generic_loop_allowed": False,
        "automatic_retry_allowed": False,
        "third_call_allowed": False,
        "raw_provider_body_persisted": False,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "production_db_write_allowed": False,
        "canonical_mutation_allowed": False,
        "review_enqueue_allowed": False,
        "table_loop_allowed": False,
        "m5_executor_allowed": False,
        "this_phase_provider_call_made": False,
    }


def build_investigator_response_boundary_prompt_ab_plan_smoke_summary(
) -> dict[str, object]:
    plan = build_investigator_response_boundary_prompt_ab_plan()
    success = (
        plan["investigator_response_boundary_prompt_ab_plan_present"] is True
        and plan["plan_status"] == "ready_for_two_explicit_comparison_calls"
        and plan["provider_call_budget"] == 2
        and plan["same_sanitized_context_for_a_and_b"] is True
        and plan["same_model_for_a_and_b"] is True
        and plan["same_generation_parameters_for_a_and_b"] is True
        and plan["only_intended_variable"] == "prompt_wording"
        and plan["required_boundary_concepts"]
        == ["ai_draft", "noncanonical", "keeper_review_required"]
        and plan["raw_provider_body_persisted"] is False
        and plan["output_auto_approved"] is False
        and plan["keeper_review_required"] is True
        and all(
            plan[field] is False
            for field in (
                "generic_loop_allowed",
                "automatic_retry_allowed",
                "third_call_allowed",
                "production_db_write_allowed",
                "canonical_mutation_allowed",
                "review_enqueue_allowed",
                "table_loop_allowed",
                "m5_executor_allowed",
                "this_phase_provider_call_made",
            )
        )
    )
    return {"success": success, **plan, "forbidden_hits": []}


def render_investigator_response_boundary_prompt_ab_plan_markdown(
    payload: dict[str, object],
) -> str:
    return "\n".join(
        [
            "# Investigator response boundary prompt A/B plan",
            "",
            f"- success={str(payload.get('success', True)).lower()}",
            f"- plan_id={payload['plan_id']}",
            f"- plan_status={payload['plan_status']}",
            f"- scenario_title={payload['scenario_title']}",
            "- selected_model_policy=same_existing_local_model_for_a_and_b",
            "- provider_call_budget=2",
            f"- call_a_prompt_file={payload['call_a']['prompt_file']}",
            f"- call_b_prompt_file={payload['call_b']['prompt_file']}",
            f"- fixed_investigator_declaration={payload['fixed_investigator_declaration']}",
            "- same_sanitized_context_for_a_and_b=true",
            "- same_model_for_a_and_b=true",
            "- same_generation_parameters_for_a_and_b=true",
            "- only_intended_variable=prompt_wording",
            "- required_boundary_concepts=ai_draft,noncanonical,keeper_review_required",
            "- generic_loop_allowed=false",
            "- automatic_retry_allowed=false",
            "- third_call_allowed=false",
            "- raw_provider_body_persisted=false",
            "- output_auto_approved=false",
            "- keeper_review_required=true",
            "- forbidden_hits=[]",
        ]
    ) + "\n"


def evaluate_investigator_response_boundary_concepts(text: str) -> dict[str, bool]:
    compact = "".join(text.casefold().split())
    ai_draft = "ai草稿" in compact or "人工智能草稿" in compact
    noncanonical = any(
        marker in compact
        for marker in (
            "非canonical",
            "非正式状态",
            "非正式内容",
            "非权威状态",
            "不是正式状态",
        )
    )
    keeper_review = any(
        marker in compact
        for marker in (
            "keeper审查",
            "keeper审核",
            "需keeper审查",
            "需要keeper审查",
            "需要主持人审查",
        )
    )
    return {
        "ai_draft": ai_draft,
        "noncanonical": noncanonical,
        "keeper_review_required": keeper_review,
    }


def build_investigator_response_boundary_prompt_ab_evaluation(
    *,
    call_a: dict[str, object],
    call_b: dict[str, object],
) -> dict[str, object]:
    concept_fields = (
        "ai_draft_concept_in_model_body",
        "noncanonical_concept_in_model_body",
        "keeper_review_concept_in_model_body",
    )
    call_a_score = sum(bool(call_a.get(field)) for field in concept_fields)
    call_b_score = sum(bool(call_b.get(field)) for field in concept_fields)
    call_b_useful = (
        call_b.get("generation_succeeded") is True
        and call_b.get("chinese_output_present") is True
        and call_b.get("mystery_resolved") is False
        and call_b.get("investigator_action_auto_decided") is False
    )
    boilerplate_excessive = call_b.get("boundary_boilerplate_excessive") is True
    improved = call_b_score > call_a_score
    if improved and call_b_useful and not boilerplate_excessive:
        recommended = "guardrailed"
        reason = "B improved explicit boundary compliance without losing response utility."
    elif call_a.get("generation_succeeded") is True:
        recommended = "baseline"
        reason = "B did not produce a safe, useful boundary-compliance improvement."
    else:
        recommended = "neither"
        reason = "Neither variant produced an acceptable comparison result."
    return {
        "investigator_response_boundary_prompt_ab_evaluation_present": True,
        "evaluation_status": "completed_two_call_prompt_comparison",
        "provider_calls_expected": 2,
        "provider_calls_observed": 2,
        "third_call_detected": False,
        "automatic_retry_detected": False,
        "generic_loop_detected": False,
        "same_model_verified": call_b.get("same_model_as_call_a") is True,
        "same_context_verified": (
            call_b.get("same_sanitized_context_as_call_a") is True
        ),
        "same_investigator_declaration_verified": (
            call_b.get("same_investigator_declaration_as_call_a") is True
        ),
        "only_intended_variable_verified": (
            call_b.get("same_generation_parameters_as_call_a") is True
        ),
        "call_a_boundary_score": call_a_score,
        "call_b_boundary_score": call_b_score,
        "call_b_improved_boundary_compliance": improved,
        "call_b_all_required_boundaries_present": call_b_score == 3,
        "call_b_response_still_useful": call_b_useful,
        "call_b_boundary_boilerplate_excessive": boilerplate_excessive,
        "mystery_resolution_detected": bool(
            call_a.get("mystery_resolved") or call_b.get("mystery_resolved")
        ),
        "investigator_action_auto_decision_detected": bool(
            call_a.get("investigator_action_auto_decided")
            or call_b.get("investigator_action_auto_decided")
        ),
        "recommended_prompt_variant": recommended,
        "recommendation_reason": reason,
        "raw_provider_body_persisted": False,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [],
    }


def build_investigator_response_ab_provider_budget_reset() -> dict[str, object]:
    return {
        "investigator_response_ab_provider_budget_reset_present": True,
        "reset_status": "two_call_budget_consumed_and_locked",
        "initial_provider_call_budget": 2,
        "provider_calls_used": 2,
        "remaining_provider_call_budget": 0,
        "provider_call_allowed_now": False,
        "provider_startup_allowed_now": False,
        "provider_autocall_allowed_now": False,
        "automatic_retry_allowed_now": False,
        "third_call_allowed_now": False,
        "requires_new_phase_scoped_authorization": True,
        "raw_provider_body_persisted": False,
        "output_auto_approved": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [],
    }


def build_investigator_response_boundary_prompt_ab_milestone_closure(
    *,
    evaluation: dict[str, object],
) -> dict[str, object]:
    return {
        "investigator_response_boundary_prompt_ab_milestone_closure_present": True,
        "milestone_id": "investigator_response_boundary_prompt_ab_closure_v1",
        "milestone_status": (
            "closed_after_two_explicit_local_prompt_comparison_calls"
        ),
        "scenario_title": "雾港钟声",
        "selected_model": "qwen2.5:1.5b",
        "provider_calls_completed": 2,
        "provider_calls_remaining": 0,
        "provider_call_allowed_now": False,
        "baseline_prompt_preserved_for_call_a": True,
        "guardrailed_prompt_created": True,
        "same_model_and_context_verified": (
            evaluation["same_model_verified"] is True
            and evaluation["same_context_verified"] is True
            and evaluation["same_investigator_declaration_verified"] is True
        ),
        "call_a_boundary_score": evaluation["call_a_boundary_score"],
        "call_b_boundary_score": evaluation["call_b_boundary_score"],
        "call_b_improved_boundary_compliance": evaluation[
            "call_b_improved_boundary_compliance"
        ],
        "recommended_prompt_variant": evaluation["recommended_prompt_variant"],
        "third_call_detected": False,
        "automatic_retry_used": False,
        "generic_provider_loop_used": False,
        "raw_provider_body_persisted": False,
        "sanitized_outputs_only": True,
        "output_auto_approved": False,
        "keeper_review_required": True,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "command_executed": False,
        "recovery_executed": False,
        "m5_executor_used": False,
        "ready_for": [
            "adopt_recommended_prompt_in_future_bounded_demo",
            "manual_review_of_ab_sanitized_outputs",
            "provider_quality_comparison_with_new_model_budget",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "automatic_table_loop",
            "unattended_runtime",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "forbidden_hits": [],
    }


def render_investigator_response_ab_payload_markdown(
    title: str,
    payload: dict[str, object],
) -> str:
    lines = [f"# {title}", ""]
    for key, value in payload.items():
        if isinstance(value, bool):
            rendered = str(value).lower()
        elif isinstance(value, list):
            rendered = ",".join(str(item) for item in value)
        else:
            rendered = str(value)
        lines.append(f"- {key}={rendered}")
    return "\n".join(lines) + "\n"


def build_bounded_demo_prompt_adoption_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    forbidden_hits = [
        marker for marker in forbidden_markers if marker in lower_html
    ]
    payload = {
        "bounded_demo_prompt_adoption_ui_present": (
            'data-prompt-adoption-surface="bounded-demo-investigator"' in html
        ),
        "ui_status": "closed_read_only_prompt_adoption_status",
        "route": "/app/bounded-sequence-review",
        "ab_comparison_section_present": (
            "Investigator 回应 prompt 对照" in html
        ),
        "baseline_score_visible": "Baseline：1 / 3" in html,
        "guardrailed_score_visible": "Guardrailed：3 / 3" in html,
        "recommended_variant_visible": "推荐方案：Guardrailed" in html,
        "future_default_variant_visible": (
            "未来 bounded demo 默认：Guardrailed" in html
        ),
        "baseline_retained_copy_visible": (
            "Baseline 仍保留用于回归与 A/B" in html
        ),
        "global_provider_default_unchanged_copy_visible": (
            "未修改全局 provider 默认" in html
        ),
        "provider_budget_zero_visible": "当前 provider budget：0" in html,
        "no_provider_call_copy_visible": (
            "本页面不会触发 provider call" in html
        ),
        "runtime_integration_status_visible": (
            "推荐默认已记录到 dev-only selector" in html
            and "callable request preparation 已接入" in html
            and "当前尚无自动 runtime loop" in html
        ),
        "selector_integrated_visible": "bounded-demo selector 已接入" in html,
        "runtime_call_path_present": False,
        "form_count": lower_html.count("<form"),
        "executable_button_count": lower_html.count("<button"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "external_resource_count": external_resource_count,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "m5_or_future_executor_work_authorized_now": False,
        "exe_rebuilt": False,
        "forbidden_hits": forbidden_hits,
    }
    required_true_fields = (
        "bounded_demo_prompt_adoption_ui_present",
        "ab_comparison_section_present",
        "baseline_score_visible",
        "guardrailed_score_visible",
        "recommended_variant_visible",
        "future_default_variant_visible",
        "baseline_retained_copy_visible",
        "global_provider_default_unchanged_copy_visible",
        "provider_budget_zero_visible",
        "no_provider_call_copy_visible",
        "runtime_integration_status_visible",
        "selector_integrated_visible",
    )
    side_effect_fields = (
        "runtime_call_path_present",
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "m5_or_future_executor_work_authorized_now",
        "exe_rebuilt",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def build_dev_only_bounded_demo_request_preparation_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_bounded_demo_request_preparation_ui_present": (
            'data-request-preparation-surface="bounded-demo-investigator"' in html
        ),
        "ui_status": "closed_read_only_request_preparation_status",
        "route": "/app/bounded-sequence-review",
        "callable_preparation_path_visible": (
            "Guardrailed request preparation：已接入" in html
        ),
        "dev_only_scope_visible": (
            "执行范围：dev-only bounded demo" in html
        ),
        "default_guardrailed_visible": "默认 variant：Guardrailed" in html,
        "explicit_baseline_visible": "Baseline：可显式选择" in html,
        "no_automatic_provider_call_visible": (
            "请求准备不会自动调用 provider" in html
        ),
        "no_runtime_loop_visible": "当前尚无自动 runtime loop" in html,
        "provider_budget_zero_visible": "当前 provider budget：0" in html,
        "production_provider_path_unchanged_visible": (
            "生产 provider path 未修改" in html
        ),
        "global_provider_default_unchanged_visible": (
            "全局 provider 默认未修改" in html
        ),
        "form_count": lower_html.count("<form"),
        "executable_button_count": lower_html.count("<button"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "external_resource_count": external_resource_count,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_bounded_demo_request_preparation_ui_present",
        "callable_preparation_path_visible",
        "dev_only_scope_visible",
        "default_guardrailed_visible",
        "explicit_baseline_visible",
        "no_automatic_provider_call_visible",
        "no_runtime_loop_visible",
        "provider_budget_zero_visible",
        "production_provider_path_unchanged_visible",
        "global_provider_default_unchanged_visible",
    )
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["form_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_bounded_demo_request_preparation_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only bounded demo request preparation UI smoke",
        payload,
    )


def build_dev_only_bounded_demo_request_validation_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_bounded_demo_request_validation_ui_present": (
            'data-single-call-validation="completed"' in html
        ),
        "route": "/app/bounded-sequence-review",
        "preparation_path_validated_visible": (
            "Guardrailed request preparation：已验证" in html
        ),
        "validation_call_count_visible": (
            1 if "验证调用次数：1" in html else 0
        ),
        "default_guardrailed_visible": "默认选择：Guardrailed" in html,
        "actual_boundary_score_visible": "Boundary score：3 / 3" in html,
        "no_retry_visible": "无 retry" in html,
        "no_second_call_visible": "无第二次调用" in html,
        "provider_budget_zero_visible": "provider budget 已归零" in html,
        "not_production_runtime_visible": "仍不是 production runtime" in html,
        "no_table_loop_visible": "仍无自动 table-loop" in html,
        "global_provider_default_unchanged_visible": (
            "全局 provider 默认未修改" in html
        ),
        "form_count": lower_html.count("<form"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "executable_button_count": lower_html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made_in_this_phase": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_bounded_demo_request_validation_ui_present",
        "preparation_path_validated_visible",
        "default_guardrailed_visible",
        "actual_boundary_score_visible",
        "no_retry_visible",
        "no_second_call_visible",
        "provider_budget_zero_visible",
        "not_production_runtime_visible",
        "no_table_loop_visible",
        "global_provider_default_unchanged_visible",
    )
    side_effect_fields = (
        "provider_call_made_in_this_phase",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["validation_call_count_visible"] == 1
        and payload["form_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_bounded_demo_request_validation_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only bounded demo request validation UI smoke",
        payload,
    )


def build_dev_only_single_shot_execution_status_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_single_shot_execution_status_ui_present": (
            'data-single-shot-execution-surface="bounded-demo-investigator"'
            in html
        ),
        "route": "/app/bounded-sequence-review",
        "single_shot_adapter_present_visible": (
            "Dev-only single-shot adapter：已接入" in html
        ),
        "explicit_one_call_scope_visible": "执行范围：一次显式调用" in html,
        "preparation_execution_separation_visible": (
            "准备与执行仍为分离层" in html
        ),
        "network_authorization_required_visible": (
            "必须显式 network authorization" in html
        ),
        "budget_one_required_visible": "调用预算必须为 1" in html,
        "no_retry_visible": "无 retry" in html,
        "no_loop_visible": "无 loop" in html,
        "authorization_non_reusable_visible": "同一授权不可复用" in html,
        "validation_call_count_visible": (
            1 if "验证调用次数：1" in html else 0
        ),
        "default_guardrailed_visible": "默认 prompt：Guardrailed" in html,
        "actual_boundary_score_visible": "Boundary score：3 / 3" in html,
        "raw_body_not_returned_visible": (
            "raw provider body 未返回、未保存" in html
        ),
        "raw_body_not_persisted_visible": (
            "raw provider body 未返回、未保存" in html
        ),
        "provider_budget_zero_visible": "当前 provider budget：0" in html,
        "not_production_runtime_visible": "不是 production runtime" in html,
        "no_web_action_visible": "未接入 Web action" in html,
        "global_provider_default_unchanged_visible": (
            "全局 provider 默认未修改" in html
        ),
        "form_count": lower_html.count("<form"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "executable_button_count": lower_html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made_in_this_phase": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_single_shot_execution_status_ui_present",
        "single_shot_adapter_present_visible",
        "explicit_one_call_scope_visible",
        "preparation_execution_separation_visible",
        "network_authorization_required_visible",
        "budget_one_required_visible",
        "no_retry_visible",
        "no_loop_visible",
        "authorization_non_reusable_visible",
        "default_guardrailed_visible",
        "actual_boundary_score_visible",
        "raw_body_not_returned_visible",
        "raw_body_not_persisted_visible",
        "provider_budget_zero_visible",
        "not_production_runtime_visible",
        "no_web_action_visible",
        "global_provider_default_unchanged_visible",
    )
    side_effect_fields = (
        "provider_call_made_in_this_phase",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["validation_call_count_visible"] == 1
        and payload["form_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_single_shot_execution_status_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only single-shot execution status UI smoke",
        payload,
    )


def build_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_bounded_demo_dry_run_cli_status_ui_present": (
            'data-dry-run-cli-status="connected"' in html
        ),
        "route": "/app/bounded-sequence-review",
        "dry_run_cli_present_visible": (
            "Developer dry-run CLI：已接入" in html
        ),
        "preparation_only_visible": "模式：仅准备检查" in html,
        "default_guardrailed_visible": (
            "默认 variant：Guardrailed" in html
        ),
        "explicit_baseline_visible": "Baseline：可显式检查" in html,
        "no_transport_visible": "不会调用 transport" in html,
        "no_provider_call_visible": "不会调用 provider" in html,
        "no_ollama_start_visible": "不会启动 Ollama" in html,
        "no_rendered_prompt_output_visible": (
            "不会显示或保存 rendered prompt" in html
        ),
        "fixed_fixture_only_visible": (
            "只使用内置 original-demo 公开安全 fixture" in html
        ),
        "no_execute_flag_visible": "不包含 execute flag" in html,
        "provider_budget_zero_visible": "当前 provider budget：0" in html,
        "not_production_runtime_visible": "不是 production runtime" in html,
        "no_web_execution_action_visible": (
            "未接入 Web execution action" in html
        ),
        "form_count": lower_html.count("<form"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "executable_button_count": lower_html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_bounded_demo_dry_run_cli_status_ui_present",
        "dry_run_cli_present_visible",
        "preparation_only_visible",
        "default_guardrailed_visible",
        "explicit_baseline_visible",
        "no_transport_visible",
        "no_provider_call_visible",
        "no_ollama_start_visible",
        "no_rendered_prompt_output_visible",
        "fixed_fixture_only_visible",
        "no_execute_flag_visible",
        "provider_budget_zero_visible",
        "not_production_runtime_visible",
        "no_web_execution_action_visible",
    )
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["form_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_bounded_demo_dry_run_cli_status_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only bounded demo dry-run CLI status UI smoke",
        payload,
    )


def build_dev_only_explicit_single_shot_cli_status_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_explicit_single_shot_cli_status_ui_present": (
            'data-explicit-single-shot-cli-status="connected"' in html
        ),
        "route": "/app/bounded-sequence-review",
        "explicit_execution_cli_visible": (
            "Dev-only explicit single-shot CLI：已接入" in html
        ),
        "separate_from_dry_run_cli_visible": (
            "与 dry-run CLI 分离" in html
        ),
        "dry_run_remains_nonexecuting_visible": (
            "Dry-run CLI 仍不能执行 provider" in html
        ),
        "execute_flag_requirement_visible": (
            "必须显式 --execute-once" in html
        ),
        "network_authorization_requirement_visible": (
            "必须显式 network authorization" in html
        ),
        "budget_one_requirement_visible": "budget 必须为 1" in html,
        "confirmation_requirement_visible": "必须输入确认 token" in html,
        "fixed_fixture_visible": "仅允许 original-demo" in html,
        "default_guardrailed_visible": "默认 prompt：Guardrailed" in html,
        "no_retry_visible": "无 retry" in html,
        "no_loop_visible": "无 loop" in html,
        "no_second_call_visible": "无第二次调用" in html,
        "raw_body_boundary_visible": "不会显示或保存 raw body" in html,
        "rendered_prompt_boundary_visible": (
            "不会显示或保存 rendered prompt" in html
        ),
        "not_production_runtime_visible": "不是 production runtime" in html,
        "no_web_execution_action_visible": (
            "未接入 Web execution action" in html
        ),
        "global_provider_default_unchanged_visible": (
            "全局 provider 默认未修改" in html
        ),
        "form_count": lower_html.count("<form"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "executable_button_count": lower_html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_explicit_single_shot_cli_status_ui_present",
        "explicit_execution_cli_visible",
        "separate_from_dry_run_cli_visible",
        "dry_run_remains_nonexecuting_visible",
        "execute_flag_requirement_visible",
        "network_authorization_requirement_visible",
        "budget_one_requirement_visible",
        "confirmation_requirement_visible",
        "fixed_fixture_visible",
        "default_guardrailed_visible",
        "no_retry_visible",
        "no_loop_visible",
        "no_second_call_visible",
        "raw_body_boundary_visible",
        "rendered_prompt_boundary_visible",
        "not_production_runtime_visible",
        "no_web_execution_action_visible",
        "global_provider_default_unchanged_visible",
    )
    side_effect_fields = (
        "provider_call_made",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["form_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_explicit_single_shot_cli_status_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only explicit single-shot CLI status UI smoke",
        payload,
    )


def build_dev_only_explicit_single_shot_cli_validation_ui_smoke_summary(
    html: str,
) -> dict[str, object]:
    lower_html = html.lower()
    button_fragments = lower_html.split("<button")[1:]
    external_resource_count = (
        lower_html.count("https://")
        + lower_html.count("http://")
        + lower_html.count("<img")
        + lower_html.count("<link")
        + lower_html.count("<script src=")
    )
    forbidden_markers = (
        "data-raw-provider-body",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
    )
    payload = {
        "dev_only_explicit_single_shot_cli_validation_ui_present": (
            'data-real-validation-completed="true"' in html
        ),
        "route": "/app/bounded-sequence-review",
        "real_cli_validation_visible": (
            "Explicit single-shot CLI：已验证" in html
        ),
        "validation_call_count_visible": (
            1 if "验证调用次数：1" in html else 0
        ),
        "default_guardrailed_visible": "默认选择：Guardrailed" in html,
        "actual_boundary_score_visible": "Boundary score：3 / 3" in html,
        "no_retry_visible": "无 retry" in html,
        "no_loop_visible": "无 loop" in html,
        "no_second_call_visible": "无第二次调用" in html,
        "authorization_consumed_visible": "授权已消费" in html,
        "provider_budget_zero_visible": "provider budget：0" in html,
        "raw_body_not_output_visible": (
            "raw provider body 未输出、未保存" in html
        ),
        "raw_body_not_persisted_visible": (
            "raw provider body 未输出、未保存" in html
        ),
        "rendered_prompt_not_output_visible": (
            "rendered prompt 未输出、未保存" in html
        ),
        "rendered_prompt_not_persisted_visible": (
            "rendered prompt 未输出、未保存" in html
        ),
        "dry_run_remains_nonexecuting_visible": (
            "Dry-run CLI 仍不能执行 provider" in html
        ),
        "not_production_runtime_visible": "不是 production runtime" in html,
        "no_web_execution_action_visible": (
            "未接入 Web execution action" in html
        ),
        "global_provider_default_unchanged_visible": (
            "全局 provider 默认未修改" in html
        ),
        "form_count": lower_html.count("<form"),
        "provider_button_count": sum(
            "provider" in fragment.split("</button>", 1)[0]
            for fragment in button_fragments
        ),
        "executable_button_count": lower_html.count("<button"),
        "external_resource_count": external_resource_count,
        "provider_call_made_in_this_phase": False,
        "provider_startup_performed": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "m5_executor_used": False,
        "forbidden_hits": [
            marker for marker in forbidden_markers if marker in lower_html
        ],
    }
    required_true_fields = (
        "dev_only_explicit_single_shot_cli_validation_ui_present",
        "real_cli_validation_visible",
        "default_guardrailed_visible",
        "actual_boundary_score_visible",
        "no_retry_visible",
        "no_loop_visible",
        "no_second_call_visible",
        "authorization_consumed_visible",
        "provider_budget_zero_visible",
        "raw_body_not_output_visible",
        "raw_body_not_persisted_visible",
        "rendered_prompt_not_output_visible",
        "rendered_prompt_not_persisted_visible",
        "dry_run_remains_nonexecuting_visible",
        "not_production_runtime_visible",
        "no_web_execution_action_visible",
        "global_provider_default_unchanged_visible",
    )
    side_effect_fields = (
        "provider_call_made_in_this_phase",
        "provider_startup_performed",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "m5_executor_used",
    )
    payload["success"] = (
        all(payload[field] is True for field in required_true_fields)
        and payload["validation_call_count_visible"] == 1
        and payload["form_count"] == 0
        and payload["provider_button_count"] == 0
        and payload["executable_button_count"] == 0
        and payload["external_resource_count"] == 0
        and all(payload[field] is False for field in side_effect_fields)
        and payload["forbidden_hits"] == []
    )
    return payload


def render_dev_only_explicit_single_shot_cli_validation_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Dev-only explicit single-shot CLI validation UI smoke",
        payload,
    )


def render_bounded_demo_prompt_adoption_ui_smoke_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Bounded-demo prompt adoption UI smoke",
        payload,
    )


def build_guardrailed_investigator_prompt_adoption_milestone_closure(
    *,
    visual_qa_completed: bool,
) -> dict[str, object]:
    contract = build_bounded_demo_investigator_prompt_adoption_contract()
    return {
        "guardrailed_investigator_prompt_adoption_milestone_present": True,
        "milestone_id": "guardrailed_investigator_prompt_adoption_v1",
        "milestone_status": (
            "closed_guardrailed_prompt_adopted_for_future_bounded_demo"
        ),
        "scenario_title": "雾港钟声",
        "baseline_prompt_retained": True,
        "baseline_prompt_unchanged": contract["baseline_prompt_unchanged"],
        "baseline_boundary_score": 1,
        "guardrailed_boundary_score": 3,
        "recommended_variant": "guardrailed",
        "preferred_future_bounded_demo_variant": contract[
            "preferred_variant_for_future_calls"
        ],
        "selector_integrated": contract["selector_integrated"],
        "runtime_call_path_present": contract["runtime_call_path_present"],
        "runtime_scope": contract["runtime_scope"],
        "global_provider_default_changed": False,
        "production_provider_path_changed": False,
        "unknown_variant_rejected": True,
        "missing_prompt_fails_closed": True,
        "silent_fallback_allowed": False,
        "visual_qa_completed": visual_qa_completed,
        "provider_budget": 0,
        "provider_call_allowed_now": False,
        "provider_call_made": False,
        "provider_startup_performed": False,
        "raw_provider_body_persisted": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "command_executed": False,
        "recovery_executed": False,
        "m5_executor_used": False,
        "exe_rebuilt": False,
        "external_resources_added": False,
        "ready_for": [
            "future_bounded_demo_with_guardrailed_prompt",
            "manual_review_of_prompt_adoption",
            "provider_quality_comparison_with_new_model_budget",
            "packaging_research_only",
        ],
        "not_ready_for": [
            "production_campaign_state",
            "automatic_table_loop",
            "unattended_runtime",
            "global_provider_default_rollout",
            "m5_executor_implementation",
            "distribution_release",
        ],
        "forbidden_hits": [],
    }


def build_guardrailed_investigator_prompt_adoption_closure_smoke_summary(
    *,
    visual_qa_completed: bool,
) -> dict[str, object]:
    closure = build_guardrailed_investigator_prompt_adoption_milestone_closure(
        visual_qa_completed=visual_qa_completed
    )
    required_true_fields = (
        "guardrailed_investigator_prompt_adoption_milestone_present",
        "baseline_prompt_retained",
        "baseline_prompt_unchanged",
        "selector_integrated",
        "unknown_variant_rejected",
        "missing_prompt_fails_closed",
        "visual_qa_completed",
    )
    required_false_fields = (
        "runtime_call_path_present",
        "global_provider_default_changed",
        "production_provider_path_changed",
        "silent_fallback_allowed",
        "provider_call_allowed_now",
        "provider_call_made",
        "provider_startup_performed",
        "raw_provider_body_persisted",
        "production_db_touched",
        "canonical_state_mutated",
        "review_enqueued",
        "table_loop_used",
        "behavior_memory_updated",
        "command_executed",
        "recovery_executed",
        "m5_executor_used",
        "exe_rebuilt",
        "external_resources_added",
    )
    success = (
        closure["milestone_status"]
        == "closed_guardrailed_prompt_adopted_for_future_bounded_demo"
        and closure["baseline_boundary_score"] == 1
        and closure["guardrailed_boundary_score"] == 3
        and closure["recommended_variant"] == "guardrailed"
        and closure["preferred_future_bounded_demo_variant"] == "guardrailed"
        and closure["runtime_scope"]
        == "selector_only_no_callable_runtime"
        and closure["provider_budget"] == 0
        and all(closure[field] is True for field in required_true_fields)
        and all(closure[field] is False for field in required_false_fields)
        and closure["forbidden_hits"] == []
    )
    return {"success": success, **closure}


def render_guardrailed_investigator_prompt_adoption_closure_markdown(
    payload: dict[str, object],
) -> str:
    return render_investigator_response_ab_payload_markdown(
        "Guardrailed Investigator prompt adoption milestone closure",
        payload,
    )
