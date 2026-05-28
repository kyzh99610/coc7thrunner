from __future__ import annotations

from pathlib import Path

from coc_runner.application.ai_sandbox_artifact_browser_fixtures import (
    build_sample_artifact_browser_view_model,
)
from coc_runner.application.ai_sandbox_internal_shell_view_model_adapter import (
    AiSandboxInternalShellViewModelAdapter,
)
from coc_runner.api.routes.ai_sandbox_internal_shell import (
    render_ai_sandbox_internal_shell_html,
)
from coc_runner.cli.ai_sandbox_generated_full_auto_replay_viewer import (
    render_replay_viewer_html,
)
from coc_runner.cli.ai_sandbox_generated_provider_full_auto_report_html import (
    render_generated_provider_full_auto_report_html,
)
from coc_runner.cli.ai_sandbox_internal_shell_static_mock import (
    render_internal_shell_static_mock_html,
)
from scripts.build_generated_full_auto_m0_demo_bundle import render_index_html
from scripts.build_generated_full_auto_variant_gallery import render_gallery_index_html


def test_report_html_contains_zh_cn_ux_copy() -> None:
    html = render_generated_provider_full_auto_report_html(
        run_payload=_run_payload(),
        preview_markdown="Preview Markdown",
        summary_markdown="Summary Markdown",
    )

    for text in (
        "AI 沙盒",
        "自动生成剧本",
        "自动生成调查员队伍",
        "逐轮时间线",
        "CoC 规则提示",
        "线索推进",
    ):
        assert text in html


def test_replay_viewer_contains_zh_cn_ux_copy() -> None:
    html = render_replay_viewer_html(
        run_payload=_run_payload(),
        preview_markdown="Preview Markdown",
        summary_markdown="Summary Markdown",
    )

    for text in ("回放 / 观察者视图", "观察者摘要", "CoC 规则提示"):
        assert text in html


def test_m0_bundle_index_contains_zh_cn_ux_copy() -> None:
    html = render_index_html(run_payload=_run_payload(), paths=_bundle_paths())

    for text in ("全自动 M0 塞博斗蛐蛐 Demo", "沙盒限定", "非权威状态"):
        assert text in html


def test_variant_gallery_index_contains_zh_cn_ux_copy() -> None:
    html = render_gallery_index_html(_gallery_manifest())

    for text in ("变体画廊", "塞博斗蛐蛐预览"):
        assert text in html


def test_internal_shell_static_mock_contains_zh_cn_ux_copy() -> None:
    html = render_internal_shell_static_mock_html(build_sample_artifact_browser_view_model())

    for text in ("AI 沙盒", "真实 provider 就绪状态"):
        assert text in html


def test_internal_shell_route_html_contains_zh_cn_ux_copy() -> None:
    props = AiSandboxInternalShellViewModelAdapter().adapt(
        build_sample_artifact_browser_view_model()
    )
    html = render_ai_sandbox_internal_shell_html(props)

    assert "手动 smoke 命令模板" in html


def test_english_technical_fields_are_preserved() -> None:
    combined = "\n".join(
        (
            render_generated_provider_full_auto_report_html(
                run_payload=_run_payload(),
                preview_markdown="Preview Markdown",
                summary_markdown="Summary Markdown",
            ),
            render_gallery_index_html(_gallery_manifest()),
            render_internal_shell_static_mock_html(
                build_sample_artifact_browser_view_model()
            ),
        )
    )

    for text in (
        "mock_provider",
        "not_authoritative",
        "canonical_state_mutated",
        "provider_preset",
        "variant_fingerprint",
    ):
        assert text in combined


def test_zh_cn_html_surfaces_keep_static_safety() -> None:
    surfaces = (
        render_generated_provider_full_auto_report_html(
            run_payload=_run_payload(),
            preview_markdown="Preview Markdown",
            summary_markdown="Summary Markdown",
        ),
        render_replay_viewer_html(
            run_payload=_run_payload(),
            preview_markdown="Preview Markdown",
            summary_markdown="Summary Markdown",
        ),
        render_index_html(run_payload=_run_payload(), paths=_bundle_paths()),
        render_gallery_index_html(_gallery_manifest()),
        render_internal_shell_static_mock_html(build_sample_artifact_browser_view_model()),
    )

    for html in surfaces:
        lowered = html.casefold()
        assert "<script" not in lowered
        assert "<img" not in lowered
        assert 'src="http' not in lowered


def _run_payload() -> dict[str, object]:
    return {
        "generation_id": "generation-zh-cn",
        "run_id": "run-zh-cn",
        "players": 3,
        "max_rounds": 2,
        "variant": "fog-hotel",
        "seed": "seed-fog-1",
        "variant_fingerprint": "variant-fingerprint-zh-cn",
        "generated_scenario_public_premise": "A safe public premise.",
        "generated_scenario": True,
        "generated_party": True,
        "run_completed": True,
        "stop_reason": "max_rounds_reached",
        "generation_provider_call_count": 2,
        "run_provider_call_count": 4,
        "total_provider_call_count": 6,
        "retry_count": 0,
        "timeline_count": 1,
        "memory_count": 1,
        "consequence_count": 1,
        "actor_order": ("kp", "pl-1"),
        "run_fingerprint": "run-fingerprint-zh-cn",
        "generation_fingerprint": "generation-fingerprint-zh-cn",
        "integrated_fingerprint": "integrated-fingerprint-zh-cn",
        "scenario_artifact_fingerprint": "scenario-fingerprint-zh-cn",
        "party_artifact_fingerprint": "party-fingerprint-zh-cn",
        "kp_only_truth_fingerprint": "kp-fingerprint-only",
        "scenario_quality_summary": {
            "opening_scene_summary": "Safe opening.",
            "location_count": 3,
            "npc_count": 3,
            "clue_count": 4,
            "core_clue_count": 2,
            "red_herring_count": 1,
            "clue_graph_path": "opening -> room -> reveal",
        },
        "party_quality_summary": {
            "kp_style": "slow-burn",
            "kp_pacing": "claustrophobic",
            "kp_safety_boundary": "artifact-only",
            "investigator_public_summaries": (
                {
                    "display_name": "林医生",
                    "archetype": "psychology",
                    "occupation": "physician",
                    "motivation": "protect witnesses",
                    "flaw_or_fear": "fog dreams",
                    "personal_hook": "knows the missing guest",
                    "investigation_skills": ("psychology", "medicine"),
                },
            ),
        },
        "variant_behavior_summary": {
            "behavior_label": "fog hotel",
            "summary": "slow-burn witness pressure",
            "kp_pacing_label": "slow-burn",
            "pressure_type": "SAN pressure",
            "scenario_focus_labels": ("hotel", "fog"),
            "party_archetype_labels": ("social", "psychology"),
            "rule_cue_profile": ("san_check_suggested",),
            "clue_progression_labels": ("ledger", "room evidence"),
            "variant_behavior_fingerprint": "behavior-fingerprint-zh-cn",
        },
        "party_roster": (
            {
                "role": "AI KP",
                "display_name": "Keeper",
                "actor_id": "kp",
                "archetype": "keeper",
                "occupation": "keeper",
            },
            {
                "role": "AI PL",
                "display_name": "林医生",
                "actor_id": "pl-1",
                "archetype": "psychology",
                "occupation": "physician",
            },
        ),
        "timeline": (
            {
                "round_index": 1,
                "actor_id": "kp",
                "event_kind": "keeper_prompt",
                "summary_fingerprint": "timeline-fingerprint",
                "rule_cue_types": ("clue_discovered",),
            },
        ),
        "observer_summary": {"report_id": "observer-report"},
        "rule_cue_summary": {
            "cue_count": 1,
            "cue_types": ("clue_discovered",),
            "stop_reason": "",
            "rule_cue_fingerprint": "rule-cue-fingerprint",
            "clue_progression": {
                "discovered_clue_refs": ("ledger",),
                "uncertain_clue_refs": (),
                "remaining_core_clue_count": 1,
            },
        },
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "db_written": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "mock_provider": True,
        "provider_preset": "openai-compatible-chat",
        "real_provider_mode": False,
        "actual_http_transport": False,
        "test_http_server": False,
        "real_network_call": False,
        "fake_server_evidence_not_real_success": False,
        "real_provider_touched": False,
        "raw_provider_body_persisted": False,
    }


def _bundle_paths() -> dict[str, Path]:
    return {
        "report_html": Path("generated-provider-full-auto-report.html"),
        "run_json": Path("generated-provider-full-auto-run.json"),
        "preview_md": Path("generated-provider-full-auto-preview.md"),
        "summary_md": Path("generated-provider-full-auto-run-summary.md"),
        "smoke_md": Path("generated-provider-full-auto-report-visual-smoke.md"),
        "replay_html": Path("generated-full-auto-replay-viewer.html"),
        "replay_md": Path("generated-full-auto-replay-viewer.md"),
        "replay_smoke_md": Path("generated-full-auto-replay-viewer-smoke.md"),
        "manifest": Path("generated-full-auto-m0-demo-manifest.json"),
    }


def _gallery_manifest() -> dict[str, object]:
    return {
        "gallery_fingerprint": "gallery-fingerprint-zh-cn",
        "variants": (
            {
                "variant": "fog-hotel",
                "seed": "seed-fog-1",
                "variant_fingerprint": "variant-fingerprint-zh-cn",
                "scenario_premise_label": "fog hotel premise",
                "variant_behavior_label": "slow-burn witness pressure",
                "kp_pacing_label": "slow-burn",
                "rule_cue_profile_label": "san_check_suggested",
                "clue_progression_label": "ledger / room evidence",
                "party_roster_label": "AI KP + AI PL",
                "run_fingerprint": "run-fingerprint",
                "generation_fingerprint": "generation-fingerprint",
                "integrated_fingerprint": "integrated-fingerprint",
                "report_path_label": "fog/report.html",
                "replay_viewer_path_label": "fog/replay.html",
                "bundle_index_path_label": "fog/index.html",
            },
        ),
        "mock_provider": True,
        "not_authoritative": True,
        "canonical_state_mutated": False,
        "provider_preset": "openai-compatible-chat",
    }
