from __future__ import annotations

import json
from pathlib import Path

from coc_runner.application.ai_sandbox_gui_progress_summary import (
    GAMEPLAY_EVAL_JSON_NAME,
    HTML_REPORT_NAME,
    LAUNCHER_STATUS_JSON_NAME,
    REPLAY_VIEWER_HTML_NAME,
    RUN_JSON_NAME,
    build_gui_progress_summary,
    is_safe_local_progress_path,
    render_progress_text,
    render_quality_text,
    render_timeline_text,
)


def test_progress_summary_starts_idle_without_output_dir(tmp_path: Path) -> None:
    summary = build_gui_progress_summary(
        tmp_path / "missing",
        project_root=tmp_path,
    )

    assert summary.run_state == "idle"
    assert summary.current_milestone == "Waiting to start / 等待开始"
    assert summary.timeline_items == ("Run not started",)


def test_progress_summary_handles_running_process_without_artifacts(
    tmp_path: Path,
) -> None:
    summary = build_gui_progress_summary(
        tmp_path / "run",
        running=True,
        elapsed_seconds=12,
        provider_preset="ollama-generate",
        provider_model="qwen2.5:1.5b",
        project_root=tmp_path,
    )

    assert summary.run_state == "running"
    assert summary.elapsed_seconds == 12
    assert summary.current_milestone == "Running local model... / 本地模型跑团中"
    assert "Running local model" in render_progress_text(summary)


def test_progress_summary_detects_output_directory_exists(tmp_path: Path) -> None:
    output_dir = tmp_path / "run"
    output_dir.mkdir()

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)

    assert summary.run_state == "output_dir_ready"
    assert summary.artifact_availability["output_folder"] is True
    assert summary.safe_to_open_paths["output_folder"] == str(output_dir)


def test_progress_summary_detects_launcher_status_json(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)

    assert summary.run_state == "completed"
    assert summary.artifact_availability["launcher_status_json"] is True
    assert "Launcher status detected" in summary.timeline_items


def test_progress_summary_detects_gameplay_eval_json(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)

    assert summary.artifact_availability["gameplay_eval_json"] is True
    assert "Gameplay eval detected" in summary.timeline_items


def test_progress_summary_extracts_success_rate_and_completed_runs(
    tmp_path: Path,
) -> None:
    summary = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )

    assert summary.quality_summary["success_rate"] == 1.0
    assert summary.quality_summary["completed_runs"] == 3
    assert "success_rate=1.0" in render_quality_text(summary)


def test_progress_summary_extracts_depth_labels(tmp_path: Path) -> None:
    summary = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )

    assert summary.quality_summary["overall_depth_label"] == "good-demo-investigation"
    assert summary.quality_summary["continuity_depth_label"] == "continuity-supported"
    assert summary.quality_summary["npc_memory_depth_label"] == "npc-memory-good-demo"
    assert summary.quality_summary["clue_graph_depth_label"] == "clue-graph-good-demo"


def test_progress_summary_extracts_observer_narration(tmp_path: Path) -> None:
    output_dir = _completed_output(tmp_path)
    variant_run = output_dir / "fog-hotel" / RUN_JSON_NAME
    variant_run.write_text(
        json.dumps(
            {
                "observer_narration": {
                    "spectator_readability_label": "spectator-readable",
                    "observer_narration_summary": "Investigators pressed the witness.",
                    "observer_narration_summary_zh": "调查员连续追问证词，观战节奏清晰。",
                    "next_scene_hook": "继续追查旅馆账本。",
                }
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        encoding="utf-8",
    )

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)
    quality_text = render_quality_text(summary)

    assert summary.quality_summary["spectator_readability_label"] == "spectator-readable"
    assert "observer_narration_summary_zh" in summary.quality_summary
    assert "spectator_readability_label=spectator-readable" in quality_text
    assert "调查员连续追问证词" in quality_text


def test_progress_summary_creates_human_readable_timeline(tmp_path: Path) -> None:
    summary = build_gui_progress_summary(
        _completed_output(tmp_path),
        project_root=tmp_path,
    )
    timeline = render_timeline_text(summary)

    assert "Run started" in timeline
    assert "Scenario generated" in timeline
    assert "Party generated" in timeline
    assert "Fog Hotel completed" in timeline
    assert "Locked Museum completed" in timeline
    assert "Midnight Train completed" in timeline
    assert "Replay/report ready" in timeline


def test_progress_summary_handles_missing_files_gracefully(tmp_path: Path) -> None:
    output_dir = tmp_path / "run"
    output_dir.mkdir()
    (output_dir / LAUNCHER_STATUS_JSON_NAME).write_text("{bad", encoding="utf-8")

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)

    assert summary.run_state == "output_dir_ready"
    assert summary.quality_summary["success_rate"] == 0.0


def test_progress_summary_rejects_remote_urls(tmp_path: Path) -> None:
    assert (
        is_safe_local_progress_path(
            "https://example.com/report.html",
            project_root=tmp_path,
        )
        is False
    )


def test_progress_summary_does_not_expose_raw_provider_body_or_model_output(
    tmp_path: Path,
) -> None:
    output_dir = _completed_output(tmp_path)
    status = json.loads((output_dir / LAUNCHER_STATUS_JSON_NAME).read_text())
    status["raw_provider_body"] = "secret"
    status["raw_model_output"] = "secret"
    status["failure_reason"] = "raw_model_output leaked"
    (output_dir / LAUNCHER_STATUS_JSON_NAME).write_text(
        json.dumps(status),
        encoding="utf-8",
    )

    summary = build_gui_progress_summary(output_dir, project_root=tmp_path)
    rendered = json.dumps(summary.as_payload(), ensure_ascii=False, sort_keys=True)

    assert "raw_provider_body" not in rendered
    assert "raw_model_output" not in rendered
    assert "secret" not in rendered


def _completed_output(tmp_path: Path) -> Path:
    output_dir = tmp_path / "run"
    output_dir.mkdir()
    variant_dirs = [
        output_dir / "fog-hotel",
        output_dir / "locked-museum",
        output_dir / "midnight-train",
    ]
    for variant_dir in variant_dirs:
        variant_dir.mkdir()
        (variant_dir / RUN_JSON_NAME).write_text("{}", encoding="utf-8")
    (variant_dirs[0] / REPLAY_VIEWER_HTML_NAME).write_text("safe", encoding="utf-8")
    (variant_dirs[0] / HTML_REPORT_NAME).write_text("safe", encoding="utf-8")
    launcher_payload = {
        "launcher_completed": True,
        "gameplay_eval_completed": True,
        "provider_preset": "ollama-generate",
        "provider_model": "qwen2.5:1.5b",
        "players": 2,
        "max_rounds": 3,
        "completed_runs": 3,
        "success_rate": 1.0,
        "stop_reason_counts": {"max_rounds_reached": 3},
        "overall_depth_label": "good-demo-investigation",
        "continuity_depth_label": "continuity-supported",
        "npc_memory_depth_label": "npc-memory-good-demo",
        "clue_graph_depth_label": "clue-graph-good-demo",
        "ledger_present_count": 3,
        "ledger_context_included_count": 3,
        "npc_memory_present_count": 3,
        "clue_graph_present_count": 3,
        "artifact_paths": {
            "variant_outputs": [str(path) for path in variant_dirs],
        },
    }
    eval_payload = {
        "ok": True,
        "completed_runs": 3,
        "success_rate": 1.0,
        "variant_results": [
            {
                "variant": "fog-hotel",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "locked-museum",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
            {
                "variant": "midnight-train",
                "max_rounds_reached": True,
                "stop_reason": "max_rounds_reached",
            },
        ],
    }
    (output_dir / LAUNCHER_STATUS_JSON_NAME).write_text(
        json.dumps(launcher_payload),
        encoding="utf-8",
    )
    (output_dir / GAMEPLAY_EVAL_JSON_NAME).write_text(
        json.dumps(eval_payload),
        encoding="utf-8",
    )
    return output_dir
