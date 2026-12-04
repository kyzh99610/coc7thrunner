from __future__ import annotations

import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import pytest
import httpx

from coc_runner.infrastructure.local_campaign_archive import (
    create_campaign_backup,
    export_campaign_bundle,
    import_campaign_bundle,
    prepare_campaign_restore,
    restore_campaign_backup,
)

from coc_runner.internal_local_launcher import (
    DEFAULT_EXPERIMENTAL_DEMO_PATH,
    DEFAULT_EXPERIMENTAL_LIVE_BETA_BOOT_QUERY,
    DEFAULT_ELECTRON_RUNTIME_SPEC,
    DEFAULT_HOST,
    MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE,
    EnvironmentSnapshot,
    LauncherSnapshot,
    LocalServiceManager,
    build_internal_launcher_ux_audit,
    build_internal_launcher_ux_audit_smoke_summary,
    build_internal_launcher_layout_model,
    build_internal_launcher_human_layout_smoke_summary,
    build_launcher_status_card_values,
    build_launcher_subprocess_env,
    build_electron_live_beta_command,
    build_electron_runner_command_prefix,
    build_service_command,
    collect_environment_snapshot,
    default_launcher_campaign_db_path,
    default_launcher_campaign_db_url,
    default_launcher_demo_db_url,
    default_launcher_demo_db_path,
    local_electron_runner,
    probe_healthz,
    report_fatal_launcher_error,
    resolve_project_root,
    run_headless_smoke,
    render_internal_launcher_ux_audit_smoke_markdown,
    render_internal_launcher_human_layout_smoke_markdown,
    select_launcher_demo_port,
    _campaign_open_problem,
    _campaign_restore_dialog_options,
    _campaign_restore_is_available,
    _should_surface_windowed_fatal_error,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_campaign_restore_picker_initial_filter_includes_both_backup_formats(tmp_path: Path) -> None:
    backup_dir = tmp_path / "local-data" / "backups"
    backup_dir.mkdir(parents=True)
    options = _campaign_restore_dialog_options(tmp_path)
    assert options["initialdir"] == str(backup_dir)
    assert options["filetypes"] == (
        ("本地团备份", ("*.sqlite", "*.cocsave")),
        ("本机 SQLite 备份", "*.sqlite"),
        ("CoC 单文件备份包", "*.cocsave"),
    )


def test_campaign_restore_picker_for_new_workspace_stays_in_that_folder(tmp_path: Path) -> None:
    portable_root = tmp_path / "新本地团"
    portable_root.mkdir()
    bundle = portable_root / "carried-backup.cocsave"
    bundle.write_bytes(b"local test data")
    contents_before = tuple(portable_root.iterdir())
    assert _campaign_restore_dialog_options(portable_root)["initialdir"] == str(portable_root.resolve())
    assert tuple(portable_root.iterdir()) == contents_before


def test_campaign_restore_picker_does_not_default_to_redirected_backups(tmp_path: Path) -> None:
    local = tmp_path / "campaign" / "local-data"
    local.mkdir(parents=True)
    outside = tmp_path / "not-this-campaign"
    outside.mkdir()
    try:
        (local / "backups").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this host")
    assert _campaign_restore_dialog_options(local.parent)["initialdir"] == str(local.parent.resolve())


def test_campaign_restore_can_be_previewed_after_failure_but_never_while_in_use() -> None:
    stopped = LauncherSnapshot(
        status="not_running", status_text="", url="", port=0, last_error="", owns_process=False,
    )
    assert _campaign_restore_is_available(stopped)
    assert _campaign_restore_is_available(replace(stopped, status="failed"))
    assert not _campaign_restore_is_available(replace(stopped, status="failed", owns_process=True))
    for status in ("running_external", "running", "starting", "stopping"):
        assert not _campaign_restore_is_available(replace(stopped, status=status))


def test_campaign_start_problem_explains_recovery_without_exposing_logs() -> None:
    failed = LauncherSnapshot(
        status="failed", status_text="", url="", port=0, owns_process=False,
        last_error="sqlite3.DatabaseError: file is not a database\nprivate diagnostic",
    )
    assert "无法读取本地团存档" in _campaign_open_problem(failed)
    assert "从备份恢复" in _campaign_open_problem(failed)
    assert "private diagnostic" not in _campaign_open_problem(failed)
    assert "检查环境" in _campaign_open_problem(replace(failed, last_error="access denied"))
    assert "其他本地服务" in _campaign_open_problem(replace(failed, status="running_external"))
    assert "停止本地服务" in _campaign_open_problem(replace(failed, owns_process=True))
    assert "默认浏览器" in _campaign_open_problem(
        replace(failed, owns_process=True, status="running", storage_mode="campaign"),
    )


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((DEFAULT_HOST, 0))
        return int(sock.getsockname()[1])


def _make_run_dir() -> Path:
    base_dir = PROJECT_ROOT / "test-artifacts"
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"internal_launcher_test_{uuid4().hex}"
    run_dir.mkdir()
    return run_dir


def test_internal_launcher_ux_audit_is_chinese_first_and_non_executing() -> None:
    audit = build_internal_launcher_ux_audit()
    smoke = build_internal_launcher_ux_audit_smoke_summary()
    markdown = render_internal_launcher_ux_audit_smoke_markdown(smoke)

    assert audit.launcher_ux_audit_present is True
    assert audit.launcher_ux_status == "needs_human_facing_polish"
    assert audit.current_ui_character == "internal_debug_tool"
    assert audit.target_ui_character == "local_kp_launcher"
    assert [action.action_id for action in audit.primary_actions] == [
        "new_campaign",
        "continue_campaign",
        "continue_demo",
        "fresh_demo",
        "supervised_review_shell",
    ]
    assert all(
        action.label_zh and action.label_en and action.safety_note
        for action in audit.primary_actions
    )
    for label in (
        "本地服务", "Python 环境", "ASGI App", "端口", "Local LLM",
        "Dice Backend",
    ):
        assert label in audit.status_cards
    assert audit.raw_urls_default_collapsed is True
    assert audit.advanced_diagnostics_default_collapsed is True
    assert audit.recommended_next_action
    assert "创建本地团" in audit.recommended_next_action
    for value in (
        "auto_start_provider", "auto_execute_recovery", "auto_rebuild_exe",
    ):
        assert value in audit.forbidden_ui_changes
    assert smoke["success"] is True
    assert "创建本地团 / New Campaign" in markdown
    assert "继续本地团 / Continue Campaign" in markdown
    assert "继续当前 Demo / Continue Demo" in markdown
    assert "启动全新 Demo / Start Fresh Demo" in markdown
    for field in (
        "provider_call_made", "command_executed", "automatic_retry_used",
        "background_worker_started", "production_db_touched",
        "canonical_state_mutated", "review_enqueued", "table_loop_used",
        "behavior_memory_updated", "exe_rebuilt", "file_export_performed",
        "file_copy_performed", "archive_created", "upload_performed",
        "email_sent", "filesystem_search_performed",
        "m5_or_future_executor_work_authorized_now",
        "executor_implementation_present",
    ):
        assert smoke[field] is False


def test_internal_launcher_human_layout_model_preserves_existing_actions() -> None:
    layout = build_internal_launcher_layout_model()
    smoke = build_internal_launcher_human_layout_smoke_summary()
    markdown = render_internal_launcher_human_layout_smoke_markdown(smoke)
    callbacks = layout["callback_map"]

    assert layout["title"] == "本地跑团启动器 · CoC Runner"
    assert "创建或继续你自己的本地团" in layout["subtitle"]
    assert "AI 草稿仍需主持人审查" in layout["subtitle"]
    assert layout["recommended_action_title"] == "推荐操作"
    assert layout["campaign_group_title"] == "我的本地团 / Campaign"
    assert layout["primary_group_title"] == "试玩 / Demo"
    assert [action.action_id for action in layout["campaign_actions"]] == [
        "new_campaign", "continue_campaign"
    ]
    assert layout["scenario_group_title"] == "案件模板 / Scenario"
    assert layout["tools_group_title"] == "工具 / Tools"
    assert len(layout["status_cards"]) == 6
    assert layout["raw_urls_default_collapsed"] is True
    assert layout["advanced_default_collapsed"] is True
    assert callbacks["new_campaign"] == "start_campaign_new_session"
    assert callbacks["continue_campaign"] == "start_campaign_continue"
    assert callbacks["continue_demo"] == "start_service_reuse_demo"
    assert callbacks["fresh_demo"] == "start_service_fresh_demo"
    assert callbacks["supervised_review_shell"] == "launch_electron_live_beta"
    assert callbacks["midnight_archive"] == "launch_electron_midnight_archive"
    assert callbacks["sessions_home"] == "open_browser"
    assert callbacks["recent_demo"] == "open_experimental_demo"
    assert layout["scenario_action_label"] == "启动雨夜档案馆试玩"
    assert smoke["success"] is True
    assert "本地团与 Demo 分库存放 · 不触碰 production DB" in markdown
    assert "创建本地团 / New Campaign" in markdown
    assert "启动人工监督试玩 / Start Supervised Demo" in markdown
    assert "advanced_default_collapsed=true" in markdown
    assert "raw_urls_default_collapsed=true" in markdown


def test_launcher_status_cards_hide_raw_llm_url() -> None:
    environment = EnvironmentSnapshot(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        bundled_python=Path(sys.executable),
        python_available=True,
        python_version="3.12.0",
        app_importable=True,
        local_llm_enabled=True,
        local_llm_base_url="http://127.0.0.1:11434",
        local_llm_model="qwen2.5:1.5b",
        dice_backend_mode="deterministic",
    )
    snapshot = LauncherSnapshot(
        status="running",
        status_text="本地服务运行中",
        url="http://127.0.0.1:8000/app/sessions",
        port=8000,
        last_error="",
        owns_process=False,
        environment=environment,
    )

    cards = build_launcher_status_card_values(snapshot)

    assert cards["本地服务"] == "本地服务运行中"
    assert cards["Python 环境"] == "可用 · 3.12.0"
    assert cards["ASGI App"] == "可导入"
    assert cards["端口"] == "8000"
    assert cards["Local LLM"] == "已启用 · qwen2.5:1.5b"
    assert "11434" not in cards["Local LLM"]
    assert cards["Dice Backend"] == "deterministic"


def test_internal_launcher_source_uses_human_layout_without_render_side_effects() -> None:
    source = (
        PROJECT_ROOT / "src" / "coc_runner" / "internal_local_launcher.py"
    ).read_text(encoding="utf-8")

    for text in (
        "本地跑团启动器 · CoC Runner",
        "推荐操作",
        "我的本地团 / Campaign",
        "试玩 / Demo",
        "案件模板 / Scenario",
        "工具 / Tools",
        "环境状态 / Environment Status",
        "显示高级信息 / Show Advanced Info",
        "隐藏高级信息 / Hide Advanced Info",
        "本地团与 Demo 分库存放 · 不触碰 production DB · 不自动调用模型 · AI 草稿需主持人审查",
        'style="Primary.TButton"',
        'style="Card.TLabelframe"',
    ):
        assert text in source
    assert "advanced_frame.pack(" not in source.split(
        "def _toggle_advanced()", maxsplit=1
    )[0].split("advanced_frame =", maxsplit=1)[1]
    assert 'zip(layout["primary_actions"], primary_commands, strict=True)' in source
    assert 'content_canvas.configure(yscrollcommand=content_scrollbar.set)' in source
    assert 'text="备份本地团"' in source
    assert 'text="导出单文件备份"' in source
    assert 'text="从备份恢复"' in source
    assert 'command=lambda: _backup_campaign()' in source
    assert 'command=lambda: _export_campaign()' in source
    assert 'command=lambda: _restore_campaign()' in source
    assert 'with prepare_campaign_restore(manager.project_root, Path(selected)) as preview:' in source
    restore_handler = source.split("def _restore_campaign()", 1)[1].split("def _stop_service()", 1)[0]
    assert "default=messagebox.NO" in restore_handler
    assert restore_handler.count("not _campaign_restore_is_available(manager.poll())") == 2
    assert 'campaign_frame, textvariable=campaign_notice_var' in source
    assert source.index("campaign_notice.grid(") < source.index('text="从备份恢复"')
    assert "manager.start()" not in source.split(
        "def run_launcher_window", maxsplit=1
    )[1].split("def _start_service", maxsplit=1)[0]


def test_build_service_command_uses_uvicorn_factory_without_reload() -> None:
    command = build_service_command(
        service_python=Path(r"C:\Python312\python.exe"),
        host="127.0.0.1",
        port=8123,
    )

    assert command == [
        r"C:\Python312\python.exe",
        "-m",
        "uvicorn",
        "coc_runner.main:create_app",
        "--factory",
        "--host",
        "127.0.0.1",
        "--port",
        "8123",
    ]
    assert "--reload" not in command


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.1.25", "example.test"])
def test_local_launcher_rejects_non_loopback_service_hosts(host: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        build_service_command(
            service_python=Path(sys.executable),
            host=host,
            port=8123,
        )


def test_local_launcher_normalizes_loopback_host_before_building_commands() -> None:
    service_command = build_service_command(
        service_python=Path(sys.executable),
        host="LOCALHOST.",
        port=8123,
    )
    _, electron_env, _ = build_electron_live_beta_command(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        host="LOCALHOST.",
        port=8123,
        electron_runner="npx-test",
    )

    assert service_command[service_command.index("--host") + 1] == "localhost"
    assert electron_env["COC_RUNNER_ELECTRON_HOST"] == "localhost"


def test_launcher_subprocess_env_defaults_to_isolated_demo_database(
    tmp_path: Path,
) -> None:
    env = build_launcher_subprocess_env(tmp_path, {"PATH": "test-path"})

    assert env["COC_RUNNER_DB_URL"] == default_launcher_demo_db_url(tmp_path)
    assert "/build-artifacts/local-launcher/" in env["COC_RUNNER_DB_URL"].replace(
        "\\", "/"
    )
    assert "/data/coc_runner.db" not in env["COC_RUNNER_DB_URL"]


def test_launcher_campaign_env_uses_separate_persistent_local_store(tmp_path: Path) -> None:
    env = build_launcher_subprocess_env(
        tmp_path, {"PATH": "test-path"}, storage_mode="campaign"
    )

    assert env["COC_RUNNER_DB_URL"] == default_launcher_campaign_db_url(tmp_path)
    assert default_launcher_campaign_db_path(tmp_path).parent.is_dir()
    assert not default_launcher_campaign_db_path(tmp_path).exists()
    assert env["COC_RUNNER_DB_URL"].endswith("/local-data/campaigns.sqlite")
    assert "/data/coc_runner.db" not in env["COC_RUNNER_DB_URL"]


def test_launcher_campaign_env_rejects_custom_or_production_database(
    tmp_path: Path,
) -> None:
    for db_url in (
        f"sqlite:///{(tmp_path / 'custom.sqlite').as_posix()}",
        "sqlite:///./data/coc_runner.db",
    ):
        with pytest.raises(ValueError):
            build_launcher_subprocess_env(
                tmp_path,
                {"COC_RUNNER_DB_URL": db_url},
                storage_mode="campaign",
            )
    assert not default_launcher_campaign_db_path(tmp_path).parent.exists()


def test_launcher_rejects_encoded_and_normalized_production_aliases(
    tmp_path: Path,
) -> None:
    for db_url in (
        "sqlite:///./data/../data/coc_runner.db",
        "sqlite:///./data%2Fcoc_runner.db",
    ):
        with pytest.raises(ValueError, match="data/coc_runner.db"):
            build_launcher_subprocess_env(
                tmp_path,
                {"COC_RUNNER_DB_URL": db_url},
            )


def test_launcher_rejects_symlinked_campaign_storage(tmp_path: Path) -> None:
    actual_dir = tmp_path / "outside"
    actual_dir.mkdir()
    try:
        (tmp_path / "local-data").symlink_to(actual_dir, target_is_directory=True)
    except OSError:
        pytest.skip("Symlink creation is unavailable on this host")
    with pytest.raises(ValueError, match="符号链接"):
        build_launcher_subprocess_env(
            tmp_path,
            {"PATH": "test-path"},
            storage_mode="campaign",
        )


def test_launcher_env_rejects_unknown_storage_mode(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="存档模式"):
        build_launcher_subprocess_env(tmp_path, storage_mode="unknown")


@pytest.mark.parametrize("variant", ["campaign", "demo", "explicit", "explicit-uri"])
def test_launcher_rejects_hardlinked_sqlite_storage(tmp_path: Path, variant: str) -> None:
    original = tmp_path / "data" / "coc_runner.db"
    original.parent.mkdir()
    marker = b"disposable boundary test"
    original.write_bytes(marker)
    target = {
        "campaign": default_launcher_campaign_db_path(tmp_path),
        "demo": default_launcher_demo_db_path(tmp_path),
    }.get(variant, tmp_path / "developer.sqlite")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.hardlink_to(original)
    except OSError:
        pytest.skip("Hard link creation is unavailable on this host")
    assert target.samefile(original)
    env = {"PATH": "test-path"}
    if variant == "explicit":
        env["COC_RUNNER_DB_URL"] = f"sqlite+pysqlite:///{target.as_posix()}"
    elif variant == "explicit-uri":
        env["COC_RUNNER_DB_URL"] = f"sqlite:///{target.as_uri()}?mode=rw&uri=true"
    with pytest.raises(ValueError, match="硬链接"):
        build_launcher_subprocess_env(tmp_path, env, storage_mode="campaign" if variant == "campaign" else "demo")
    assert original.read_bytes() == marker


def test_launcher_subprocess_env_preserves_explicit_dev_database(
    tmp_path: Path,
) -> None:
    dev_db_url = f"sqlite:///{(tmp_path / 'operator-dev.db').as_posix()}"

    env = build_launcher_subprocess_env(
        tmp_path,
        {"PATH": "test-path", "COC_RUNNER_DB_URL": dev_db_url},
    )

    assert env["COC_RUNNER_DB_URL"] == dev_db_url


def test_launcher_subprocess_env_rejects_production_database(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="refuses to use data/coc_runner.db"):
        build_launcher_subprocess_env(
            tmp_path,
            {
                "PATH": "test-path",
                "COC_RUNNER_DB_URL": "sqlite:///./data/coc_runner.db",
            },
        )


def test_launcher_demo_port_avoids_unknown_local_service() -> None:
    selected_port = select_launcher_demo_port(
        host=DEFAULT_HOST,
        preferred_port=8000,
        owns_process=False,
        health_probe=lambda _url: True,
    )

    assert selected_port != 8000
    assert selected_port > 0


def test_launcher_demo_port_reuses_only_owned_or_unoccupied_port() -> None:
    assert select_launcher_demo_port(
        host=DEFAULT_HOST,
        preferred_port=8000,
        owns_process=True,
        health_probe=lambda _url: True,
    ) == 8000
    assert select_launcher_demo_port(
        host=DEFAULT_HOST,
        preferred_port=8000,
        owns_process=False,
        health_probe=lambda _url: False,
    ) == 8000


def test_build_electron_live_beta_command_stays_wrapper_only_and_local() -> None:
    command, env, entry = build_electron_live_beta_command(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        host="127.0.0.1",
        port=8123,
        electron_runner="npx-test",
    )

    assert command == [
        "npx-test",
        "--yes",
        DEFAULT_ELECTRON_RUNTIME_SPEC,
        str(entry),
    ]
    assert entry == (PROJECT_ROOT / "desktop" / "electron").resolve()
    assert env["COC_RUNNER_ELECTRON_SERVICE_PYTHON"] == str(Path(sys.executable))
    assert env["COC_RUNNER_ELECTRON_HOST"] == "127.0.0.1"
    assert env["COC_RUNNER_ELECTRON_PORT"] == "8123"
    assert env["PYTHONPATH"].split(os.pathsep)[0] == str(PROJECT_ROOT / "src")
    assert env["TMP"] == str(PROJECT_ROOT / ".tmp")
    assert env["TEMP"] == str(PROJECT_ROOT / ".tmp")
    assert env["COC_RUNNER_DB_URL"] == default_launcher_demo_db_url(PROJECT_ROOT)
    assert "/data/coc_runner.db" not in env["COC_RUNNER_DB_URL"]


def test_electron_wrapper_defaults_direct_launch_to_isolated_demo_database() -> None:
    body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert '"build-artifacts"' in body
    assert '"local-launcher"' in body
    assert '"coc_runner-launcher-demo.db"' in body
    assert "targetsProductionDatabase" in body
    assert "Electron demo refuses to use data/coc_runner.db" in body


def test_electron_runner_prefers_local_pinned_install_when_available() -> None:
    run_dir = _make_run_dir()
    runner_path = local_electron_runner(run_dir)
    runner_path.parent.mkdir(parents=True)
    runner_path.write_text("", encoding="utf-8")

    command_prefix = build_electron_runner_command_prefix(project_root=run_dir)

    assert command_prefix == [str(runner_path)]


def test_electron_runner_falls_back_to_pinned_npx_without_local_install() -> None:
    run_dir = _make_run_dir()

    command_prefix = build_electron_runner_command_prefix(project_root=run_dir)

    assert command_prefix == [
        "npx.cmd" if os.name == "nt" else "npx",
        "--yes",
        DEFAULT_ELECTRON_RUNTIME_SPEC,
    ]


def test_build_electron_live_beta_command_can_target_midnight_archive_without_picker() -> None:
    command, env, _entry = build_electron_live_beta_command(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        host="127.0.0.1",
        port=8123,
        scenario_template=MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE,
        electron_runner="npx-test",
    )

    assert command == [
        "npx-test",
        "--yes",
        DEFAULT_ELECTRON_RUNTIME_SPEC,
        str((PROJECT_ROOT / "desktop" / "electron").resolve()),
        "--scenario-template",
        MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE,
    ]
    assert env["COC_RUNNER_ELECTRON_PORT"] == "8123"


def test_electron_wrapper_supports_protective_abort_recovery_click_through_smoke() -> None:
    body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert "--smoke-protective-abort" in body
    assert "COC_RUNNER_ELECTRON_SMOKE_PROTECTIVE_ABORT" in body
    assert "recovery_click_through_profile" in body
    assert "protective_abort_detected" in body
    assert "recoveryBlockerLabel" in body


def test_electron_wrapper_supports_protective_abort_continuation_branch_click_through_smoke() -> None:
    body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert "--smoke-protective-abort-continuation" in body
    assert 'options.smokeProtectiveAbortProfile = "continuation"' in body
    assert "continuation_follow_through_ready" in body
    assert "protective-abort-continuation" in body
    assert "recovery_click_through_progress" in body
    assert 'inspection.recoveryOutcomeLabel === "已进入下一段"' in body
    assert 'inspection.recoveryFollowThroughLabel === "继续下一段 bounded batch"' in body
    assert 'inspection.recoveryOutcomeLabel === "已完成当前收尾"' in body


def test_electron_wrapper_supports_real_ollama_ready_recovery_click_through_smoke() -> None:
    body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert "--smoke-real-ollama-ready-recovery" in body
    assert "smokeRealReadyRecovery: false" in body
    assert 'return "real-ollama-ready"' in body
    assert 'env.COC_RUNNER_ELECTRON_SMOKE_REAL_READY_RECOVERY = "1"' in body
    assert "COC_RUNNER_ELECTRON_SMOKE_REAL_READY_SCENARIO_TEMPLATE" in body
    assert "real_ready_continuation_chain_ready" in body
    assert "real_ready_continuation_clicked" in body
    assert "real_ready_continuation_pending_seen" in body
    assert "real_ready_continuation_result_seen" in body
    assert "real_ready_multi_hop_completed" in body
    assert "real_ready_multi_hop_boundary_seen" in body
    assert "real_ready_explicit_result_seen" in body
    assert "real_ready_terminal_follow_through_ready" in body
    assert "real_ready_terminal_follow_through_clicked" in body
    assert "real_ready_terminal_follow_through_pending_seen" in body
    assert "real_ready_terminal_follow_through_result_seen" in body
    assert "real_ready_restarted_run_reentry_ready" in body
    assert "real_ready_restarted_run_reentry_clicked" in body
    assert "real_ready_restarted_run_reentry_pending_seen" in body
    assert "real_ready_restarted_run_reentry_result_seen" in body
    assert "real_ready_second_cycle_boundary_ready" in body
    assert "real_ready_second_cycle_boundary_clicked" in body
    assert "real_ready_second_cycle_boundary_pending_seen" in body
    assert "real_ready_second_cycle_boundary_result_seen" in body
    assert "real_ready_third_session_reentry_ready" in body
    assert "real_ready_third_session_reentry_clicked" in body
    assert "real_ready_third_session_reentry_pending_seen" in body
    assert "real_ready_third_session_reentry_result_seen" in body
    assert "real_ready_third_session_multi_hop_ready" in body
    assert "real_ready_third_session_multi_hop_clicked" in body
    assert "real_ready_third_session_multi_hop_pending_seen" in body
    assert "real_ready_third_session_multi_hop_result_seen" in body
    assert "real_ready_third_session_multi_hop_boundary_seen" in body
    assert "runRecoveryLaneClickThroughFlow" in body
    assert "readyRecoveryFollowThroughPending" in body
    assert "readyRecoveryFollowThroughConverged" in body
    assert "recoveryFollowThroughCarryOverPredicate" in body
    assert "readyRecoveryFollowThroughSettled" in body
    assert "readyRecoveryFollowThroughBoundary" in body
    assert "readyRecoveryFollowThroughPendingProgressing" in body
    assert "classifyReadyRecoveryFollowThroughPendingProbe" in body
    assert "classifyReadyRecoveryPendingResult" in body
    assert "readyRecoveryFollowThroughPendingClearance" in body
    assert "classifyReadyRecoveryFollowThroughPendingClearance" in body
    assert "readyRecoveryPostClearanceFollowThrough" in body
    assert "readyRecoveryPostClearanceContinuationBoundary" in body
    assert "readyRecoveryPostClearanceContinuationPending" in body
    assert "readyRecoveryPostClearanceContinuationSettled" in body
    assert "readyRecoveryPostClearanceContinuationPendingProgressing" in body
    assert "classifyReadyRecoveryPostClearanceContinuationPending" in body
    assert "buildReadyRecoveryPostClearanceContinuationRehitVerifier" in body
    assert "buildReadyRecoveryPostClearanceContinuationPendingVerifier" in body
    assert "immediatePostFollowThroughInspection" in body
    assert "post_follow_through_settled_seen" in body
    assert "post_follow_through_settled_result_kind" in body
    assert "post_follow_through_pending_progress_seen" in body
    assert "post_follow_through_pending_stalled_seen" in body
    assert "post_follow_through_pending_probe_result_kind" in body
    assert "post_follow_through_pending_probe_persistence_kind" in body
    assert "post_follow_through_pending_clearance_seen" in body
    assert "post_follow_through_pending_clearance_progress_seen" in body
    assert "post_follow_through_pending_clearance_stalled_seen" in body
    assert "post_follow_through_pending_clearance_result_kind" in body
    assert "post_follow_through_pending_clearance_transition_kind" in body
    assert "post_clearance_follow_through_ready" in body
    assert "post_clearance_follow_through_clicked" in body
    assert "post_clearance_follow_through_pending_seen" in body
    assert "post_clearance_follow_through_result_seen" in body
    assert "post_clearance_follow_through_result_kind" in body
    assert "post_clearance_continuation_ready" in body
    assert "post_clearance_continuation_clicked" in body
    assert "post_clearance_continuation_pending_seen" in body
    assert "post_clearance_continuation_result_seen" in body
    assert "post_clearance_continuation_result_kind" in body
    assert "post_clearance_continuation_persistence_kind" in body

    assert "recovery_post_clearance_continuation_rehit_verifier" in body
    assert "recovery_post_clearance_continuation_pending_verifier" in body
    assert 'target_branch_kind: "cleared:recovery-lane -> 已进入下一段 -> continue"' in body
    assert 're_hit_verdict: continuationBoundarySeen ? "hit" : "miss"' in body
    assert 'pending_state_verdict: pendingStateVerdict' in body
    assert '"branch-miss"' in body
    assert '"settled-or-boundary"' in body
    assert '"pending-unclassified"' in body
    assert '"pending-observed-no-result"' in body
    assert '"result-without-persistence"' in body
    assert '"miss:browser-timeout"' in body
    assert '"miss:pre-clearance"' in body
    assert '"miss:continuation-click"' in body
    assert '"miss:continuation-result"' in body
    assert 'inspection.primaryActionKey === "continue"' in body
    assert 'inspection.pendingActionKey === "continue"' in body
    assert 'inspection.pendingActionKey === ""' in body
    assert 'inspection.primaryActionLabel.includes("继续下一段 bounded batch")' in body
    assert 'inspection.recoveryOutcomeLabel === "已进入下一段"' in body
    assert 'inspection.recoveryFollowThroughLabel === "继续下一段 bounded batch"' in body
    assert 'inspection.recoveryOutcomeLabel === "已完成当前收尾"' in body
    assert 'inspection.recoveryFollowThroughLabel.includes("重新 fresh 启动")' in body
    assert 'inspection.sessionLoopCanContinue && inspection.primaryActionKey === "continue"' in body
    assert 'return sawPendingProgress ? "pending-progressing" : "pending-stalled"' in body
    assert 'return `pending:${inspection.pendingActionKey}`' in body
    assert 'return `cleared:${classifyReadyContinuationResult(inspection)}`' in body
    assert '"still-pending-progressing"' in body
    assert '"still-pending-stalled"' in body
    assert 'details.ready_continuation_hops_completed = hopIndex' in body
    assert 'details.final_result_kind =' in body
    assert 'details.terminal_follow_through_label =' in body
    assert 'details.terminal_follow_through_result_kind =' in body
    assert 'details.restarted_run_reentry_result_kind =' in body
    assert 'details.restarted_run_reentry_session_id =' in body
    assert 'details.second_cycle_boundary_result_kind =' in body
    assert 'details.second_cycle_boundary_session_id =' in body
    assert 'details.third_session_reentry_result_kind =' in body
    assert 'details.third_session_reentry_session_id =' in body
    assert 'details.third_session_multi_hop_result_kind =' in body
    assert 'details.final_result_kind === "recovery-lane"' in body
    assert 'details.third_session_reentry_result_kind === "recovery-lane"' in body
    assert 'inspection.primaryActionLabel.includes("重新 fresh 启动")' in body
    assert 'inspection.pendingActionKey === "bootstrap"' in body
    assert "Electron click-through smoke 未观察到 real-ready restarted-run 第一跳结果。" in body
    assert "Electron click-through smoke 未观察到 real-ready second-cycle terminal 边界 next-state。" in body
    assert "Electron click-through smoke 未观察到 real-ready third-session 第一跳结果。" in body
    assert "Electron click-through smoke 未观察到 real-ready third-session 第二跳结果。" in body
    assert "Electron click-through smoke 未能判定 recovery follow-through pending 的 persistence 状态。" in body
    assert "Electron click-through smoke 未能判定 recovery follow-through pending-clearance transition。" in body
    assert "Electron click-through smoke 未能触发 cleared recovery boundary 的 same-source follow-through。" in body
    assert "Electron click-through smoke 未观察到 cleared recovery boundary 的 same-source fresh restart handoff。" in body
    assert "Electron click-through smoke 未观察到 cleared recovery boundary follow-through 的下一稳定态。" in body
    assert "Electron click-through smoke 未能触发 cleared recovery continuation branch 的 same-source continue。" in body
    assert "Electron click-through smoke 未观察到 cleared recovery continuation branch 的 continue handoff。" in body
    assert "Electron click-through smoke 未能判定 cleared recovery continuation branch 的结果。" in body
    assert 'inspection.runtimeGateStatus === "ready"' in body
    assert "inspection.sessionId !== followThroughSessionId" in body
    assert 'env.COC_RUNNER_LOCAL_LLM_BASE_URL = "http://127.0.0.1:11434"' in body


def test_electron_wrapper_uses_supervised_review_wording_and_720p_minimum() -> None:
    electron_body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )
    package_body = (PROJECT_ROOT / "desktop" / "electron" / "package.json").read_text(
        encoding="utf-8"
    )
    launcher_body = (
        PROJECT_ROOT / "src" / "coc_runner" / "internal_local_launcher.py"
    ).read_text(encoding="utf-8")
    react_css = (
        PROJECT_ROOT / "desktop" / "react_renderer" / "react-shell.css"
    ).read_text(encoding="utf-8")

    assert "CoC Runner - Supervised Review Shell" in electron_body
    assert "CoC Runner Supervised Review Shell" in package_body
    assert "CoC Runner Live Autonomous Beta" not in electron_body
    assert "CoC Runner Live Autonomous Beta" not in package_body
    assert "minHeight: 700" in electron_body
    assert "minWidth: 1024" in electron_body
    assert "min-height: 600px" in react_css
    assert "Electron supervised review shell" in launcher_body
    assert "AI 草稿仍需主持人审查" in launcher_body
    assert "打开 Desktop Beta" not in launcher_body


def test_electron_wrapper_supports_1280x720_visual_smoke_screenshot() -> None:
    electron_body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert "--smoke-screenshot-file" in electron_body
    assert "captureSmokeScreenshot" in electron_body
    assert "windowRef.setContentSize(1280, 720)" in electron_body
    assert "windowRef.webContents.capturePage()" in electron_body
    assert (
        'screenshot.resize({ width: 1280, height: 720, quality: "best" })'
        in electron_body
    )
    assert "screenshot_captured" in electron_body
    assert "screenshot_width" in electron_body
    assert "screenshot_height" in electron_body
    assert "screenshot_size_bytes" in electron_body


def test_electron_wrapper_supports_server_rendered_workspace_visual_smoke_route() -> None:
    electron_body = (PROJECT_ROOT / "desktop" / "electron" / "main.cjs").read_text(
        encoding="utf-8"
    )

    assert "--smoke-target-url" in electron_body
    assert "--smoke-ready-text" in electron_body
    assert "buildSmokeTargetUrl" in electron_body
    assert "Electron smoke target URL must be a local HTTP URL." in electron_body
    assert "target_route_ready" in electron_body
    assert "target_ready_text" in electron_body
    assert "Electron smoke 未在超时前加载目标 workspace 页面。" in electron_body


def test_collect_environment_snapshot_reports_real_app_entry_and_local_llm_config() -> None:
    env = os.environ.copy()
    env["COC_RUNNER_LOCAL_LLM_ENABLED"] = "1"
    env["COC_RUNNER_LOCAL_LLM_BASE_URL"] = "http://127.0.0.1:11434/v1"
    env["COC_RUNNER_LOCAL_LLM_MODEL"] = "stub-launcher-model"

    snapshot = collect_environment_snapshot(
        project_root=PROJECT_ROOT,
        env=env,
        service_python=Path(sys.executable),
    )

    assert snapshot.python_available is True
    assert snapshot.python_version
    assert snapshot.app_entry == "coc_runner.main:create_app"
    assert snapshot.app_importable is True
    assert snapshot.uvicorn_available is True
    assert snapshot.local_llm_enabled is True
    assert snapshot.local_llm_base_url == "http://127.0.0.1:11434/v1"
    assert snapshot.local_llm_model == "stub-launcher-model"
    assert snapshot.error == ""


def test_collect_environment_snapshot_resolves_default_ollama_runtime_model() -> None:
    env = os.environ.copy()
    env["COC_RUNNER_LOCAL_LLM_ENABLED"] = "1"
    env["COC_RUNNER_LOCAL_LLM_PROVIDER"] = "ollama"
    env["COC_RUNNER_LOCAL_LLM_BASE_URL"] = "http://127.0.0.1:11434"
    env["COC_RUNNER_LOCAL_LLM_MODEL"] = "local-model"

    snapshot = collect_environment_snapshot(
        project_root=PROJECT_ROOT,
        env=env,
        service_python=Path(sys.executable),
    )

    assert snapshot.local_llm_enabled is True
    assert snapshot.local_llm_base_url == "http://127.0.0.1:11434"
    assert snapshot.local_llm_model == "qwen3:14b"
    assert snapshot.error == ""


def test_collect_environment_snapshot_returns_clear_error_when_service_python_missing() -> None:
    run_dir = _make_run_dir()
    try:
        snapshot = collect_environment_snapshot(
            project_root=PROJECT_ROOT,
            service_python=run_dir / "missing-python.exe",
        )

        assert snapshot.python_available is False
        assert snapshot.app_importable is False
        assert "未找到项目虚拟环境解释器" in snapshot.error
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_frozen_launcher_uses_its_own_directory_not_an_ancestor_repository() -> None:
    run_dir = _make_run_dir()
    fake_root = run_dir / "fake-repo"
    fake_exe = fake_root / "build-artifacts" / "internal-launcher-exe" / "dist" / "CoCRunnerInternalLauncher.exe"
    fake_module = fake_root / "src" / "coc_runner" / "internal_local_launcher.py"
    try:
        (fake_root / "src" / "coc_runner").mkdir(parents=True)
        (fake_root / "pyproject.toml").write_text("[project]\nname='fake'\n", encoding="utf-8")
        (fake_root / "src" / "coc_runner" / "main.py").write_text("def create_app():\n    return None\n", encoding="utf-8")
        fake_exe.parent.mkdir(parents=True)
        fake_exe.write_text("", encoding="utf-8")
        fake_module.write_text("", encoding="utf-8")

        resolved = resolve_project_root(
            executable_path=fake_exe,
            module_path=fake_module,
            cwd=run_dir,
            frozen=True,
        )

        assert resolved == fake_exe.parent
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_local_service_manager_can_start_probe_and_stop_real_service() -> None:
    run_dir = _make_run_dir()
    port = _find_free_port()
    db_path = run_dir / "launcher-test.db"
    env = os.environ.copy()
    env["COC_RUNNER_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        port=port,
        service_python=Path(sys.executable),
        base_env=env,
    )

    try:
        assert manager.start() is True
        assert manager.wait_until_running(timeout_seconds=15.0) is True
        running_snapshot = manager.poll()
        assert running_snapshot.status == "running"
        assert probe_healthz(manager.health_url) is True
        assert manager.stop() is True
        stopped_snapshot = manager.poll()
        assert stopped_snapshot.status == "not_running"
        assert probe_healthz(manager.health_url) is False
    finally:
        if manager.snapshot().owns_process:
            manager.stop()
        shutil.rmtree(run_dir, ignore_errors=True)


def test_campaign_survives_restart_and_never_enters_demo_store(tmp_path: Path) -> None:
    campaign_db = tmp_path / "local-data" / "campaigns.sqlite"
    demo_db = tmp_path / "demo" / "demo.sqlite"
    opened_urls: list[str] = []
    env = os.environ.copy()
    env.pop("COC_RUNNER_DB_URL", None)
    env["COC_RUNNER_LOCAL_LLM_ENABLED"] = "0"
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        port=_find_free_port(),
        service_python=Path(sys.executable),
        base_env=env,
        browser_opener=lambda url: opened_urls.append(url) or True,
    )
    with (
        patch(
            "coc_runner.internal_local_launcher.default_launcher_campaign_db_path",
            return_value=campaign_db,
        ),
        patch(
            "coc_runner.internal_local_launcher.default_launcher_demo_db_path",
            return_value=demo_db,
        ),
    ):
        try:
            assert manager.start(storage_mode="campaign")
            assert manager.wait_until_running(timeout_seconds=15.0)
            assert manager.open_campaign_workspace(new_session=True)
            assert opened_urls[-1] == f"http://127.0.0.1:{manager.port}/app/setup"
            with httpx.Client(base_url=f"http://127.0.0.1:{manager.port}") as client:
                assert client.get("/app/setup").status_code == 200
                created = client.post(
                    "/app/setup",
                    data={
                        "start_request_id": "b" * 32,
                        "keeper_name": "本地团主持人",
                        "scenario_template": "fog_harbor_bells",
                        "investigator_1_name": "调查员甲",
                        "investigator_2_name": "调查员乙",
                    },
                    headers={"origin": f"http://127.0.0.1:{manager.port}"},
                    follow_redirects=False,
                )
                assert created.status_code == 303, created.text
                session_path = created.headers["location"]
                assert client.get(session_path).status_code == 200
                with httpx.Client(base_url=f"http://127.0.0.1:{manager.port}") as outsider:
                    assert outsider.get(session_path).status_code == 403
                    assert "本地团主持人" not in outsider.get("/app/sessions").text

                assert not manager.open_experimental_demo()
                assert not manager.launch_electron_live_beta()
                backup = create_campaign_backup(tmp_path)
                assert backup.session_count == 1
                portable = export_campaign_bundle(
                    tmp_path, tmp_path / "campaign-transfer.cocsave"
                )
                new_installation = tmp_path / "new-installation"
                imported = import_campaign_bundle(new_installation, portable)
                assert restore_campaign_backup(
                    new_installation, imported.path
                ).session_count == 1
                with closing(
                    sqlite3.connect(
                        new_installation / "local-data" / "campaigns.sqlite"
                    )
                ) as transferred:
                    assert transferred.execute(
                        "SELECT COUNT(*) FROM sessions"
                    ).fetchone() == (1,)
                assert manager.stop()
                assert manager.start(storage_mode="campaign")
                assert manager.wait_until_running(timeout_seconds=15.0)
                assert manager.open_campaign_workspace()
                assert opened_urls[-1] == manager.web_url
                assert client.get("/app/sessions").status_code == 200
                continued = client.get(session_path)
                assert continued.status_code == 200
                assert "本地团主持人" in continued.text

                assert client.get("/app/setup").status_code == 200
                second = client.post(
                    "/app/setup",
                    data={
                        "start_request_id": "c" * 32,
                        "keeper_name": "第二局主持人",
                        "scenario_template": "fog_harbor_bells",
                        "investigator_1_name": "调查员丙",
                    },
                    headers={"origin": f"http://127.0.0.1:{manager.port}"},
                    follow_redirects=False,
                )
                assert second.status_code == 303, second.text
                second_path = second.headers["location"]
                assert client.get(second_path).status_code == 200

                assert manager.start()
                assert manager.wait_until_running(timeout_seconds=15.0)
                demo_home = client.get("/app/sessions")
                assert demo_home.status_code == 200
                assert "本地团主持人" not in demo_home.text
                assert manager.stop()
                restored = restore_campaign_backup(tmp_path, backup.path)
                assert restored.session_count == 1
                assert restored.previous_path is not None
                assert manager.start(storage_mode="campaign")
                assert manager.wait_until_running(timeout_seconds=15.0)
                assert client.get(session_path).status_code == 200
                assert client.get(second_path).status_code == 404
                assert manager.stop()

                broken_save = b"disposable-broken-current-campaign"
                campaign_db.write_bytes(broken_save)
                assert manager.start(storage_mode="campaign")
                assert not manager.wait_until_running(timeout_seconds=15.0)
                failed = manager.poll()
                assert failed.status == "failed" and not failed.owns_process
                assert "无法读取本地团存档" in _campaign_open_problem(failed)
                assert _campaign_restore_is_available(failed)
                with prepare_campaign_restore(tmp_path, backup.path):
                    assert campaign_db.read_bytes() == broken_save
                assert campaign_db.read_bytes() == broken_save
                with prepare_campaign_restore(tmp_path, backup.path) as recovery:
                    assert _campaign_restore_is_available(manager.poll())
                    restored = recovery.restore()
                assert restored.previous_path is not None
                assert restored.previous_path.read_bytes() == broken_save
                assert manager.start(storage_mode="campaign")
                assert manager.wait_until_running(timeout_seconds=15.0)
                assert client.get(session_path).status_code == 200
                assert client.get(second_path).status_code == 404

            with sqlite3.connect(campaign_db) as connection:
                assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
                assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
                assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
            with sqlite3.connect(demo_db) as connection:
                assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0
        finally:
            if manager.snapshot().owns_process:
                manager.stop()


def test_run_headless_smoke_can_start_open_browser_and_stop_real_service() -> None:
    run_dir = _make_run_dir()
    port = _find_free_port()
    db_path = run_dir / "launcher-headless-smoke.db"
    env = os.environ.copy()
    env["COC_RUNNER_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    try:
        exit_code, payload = run_headless_smoke(
            project_root=PROJECT_ROOT,
            service_python=Path(sys.executable),
            port=port,
            base_env=env,
        )

        assert exit_code == 0
        assert payload["success"] is True
        assert payload["start_called"] is True
        assert payload["wait_until_running"] is True
        assert payload["browser_opened"] is True
        assert payload["stop_called"] is True
        assert payload["status_after_start"] == "running"
        assert payload["status_after_stop"] == "not_running"
        assert payload["browser_urls"] == [payload["experimental_demo_url"]]
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_report_fatal_launcher_error_writes_log_and_notifies_reporter() -> None:
    run_dir = _make_run_dir()
    reported: list[tuple[str, str]] = []
    try:
        log_path = report_fatal_launcher_error(
            RuntimeError("boom"),
            project_root=run_dir,
            reporter=lambda title, message: reported.append((title, message)),
        )

        assert log_path.exists() is True
        assert "RuntimeError: boom" in log_path.read_text(encoding="utf-8")
        assert reported
        assert "boom" in reported[0][1]
        assert str(log_path) in reported[0][1]
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_should_surface_windowed_fatal_error_only_for_frozen_process_without_console() -> None:
    assert _should_surface_windowed_fatal_error(frozen=True, stdout=None, stderr=None) is True
    assert _should_surface_windowed_fatal_error(frozen=True, stdout=object(), stderr=object()) is False
    assert _should_surface_windowed_fatal_error(frozen=False, stdout=None, stderr=None) is False


def test_local_service_manager_open_browser_uses_target_url() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    assert manager.open_browser() is True
    assert opened_urls == [manager.web_url]


def test_campaign_workspace_refuses_demo_or_unowned_service() -> None:
    opened_urls: list[str] = []
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=lambda url: opened_urls.append(url) or True,
    )
    with patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True):
        assert not manager.open_campaign_workspace(new_session=True)
    assert opened_urls == []
    assert "未运行本地团服务" in manager.snapshot().last_error


def test_local_service_manager_snapshot_stays_reuse_first_for_default_demo_entry() -> None:
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
    )

    snapshot = manager.snapshot()

    assert snapshot.url == manager.experimental_demo_boot_url
    assert snapshot.url != manager.experimental_demo_fresh_boot_url


def test_local_service_manager_fresh_demo_url_stays_small_launcher_level_bypass() -> None:
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
    )

    assert manager.experimental_demo_boot_url.endswith("?demo_boot=1")
    assert manager.experimental_demo_fresh_boot_url == (
        f"{manager.experimental_demo_boot_url}&fresh=1"
    )
    assert manager.experimental_demo_fresh_boot_url.startswith(manager.experimental_demo_url)


def test_local_service_manager_live_beta_url_stays_fresh_launcher_level_beta_entry() -> None:
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
    )

    assert manager.experimental_live_beta_boot_url.endswith(
        DEFAULT_EXPERIMENTAL_LIVE_BETA_BOOT_QUERY
    )
    assert manager.experimental_live_beta_boot_url.startswith(manager.experimental_demo_url)


def test_local_service_manager_midnight_archive_live_beta_url_stays_small_targeting_entry() -> None:
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
    )

    assert manager.experimental_midnight_archive_live_beta_boot_url == (
        f"{manager.experimental_demo_url}"
        "?demo_boot=1&fresh=1&live_beta=1&scenario_template=midnight_archive"
    )


@pytest.mark.parametrize("new_session", [False, True])
def test_play_workspace_opens_normal_product_entry(new_session: bool) -> None:
    opened_urls: list[str] = []
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=lambda url: opened_urls.append(url) or True,
    )
    with (
        patch.object(manager, "_process", object()),
        patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True),
    ):
        assert manager.open_play_workspace(new_session=new_session)
    assert opened_urls == [
        manager.play_loop_setup_url if new_session else manager.web_url
    ]
    assert "demo_boot" not in opened_urls[0]
    assert "experimental" not in opened_urls[0]


@pytest.mark.parametrize("new_session", [False, True])
@pytest.mark.parametrize("healthy", [False, True])
def test_play_workspace_refuses_offline_or_unowned_service(
    new_session: bool, healthy: bool,
) -> None:
    opened_urls: list[str] = []
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=lambda url: opened_urls.append(url) or True,
    )
    with patch("coc_runner.internal_local_launcher.probe_healthz", return_value=healthy):
        assert not manager.open_play_workspace(new_session=new_session)
    assert opened_urls == []


def test_launcher_primary_continue_callback_uses_product_workspace() -> None:
    import ast
    from unittest.mock import Mock

    source = (PROJECT_ROOT / "src/coc_runner/internal_local_launcher.py").read_text(
        encoding="utf-8"
    )
    tree = ast.parse(source)
    window = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "run_launcher_window"
    )
    callback = next(
        node for node in window.body
        if isinstance(node, ast.FunctionDef) and node.name == "_start_service"
    )
    manager = Mock()
    manager.poll.return_value.status = "running"
    namespace = {
        "manager": manager, "_apply_snapshot": Mock(), "STARTUP_TIMEOUT_SECONDS": 10,
    }
    exec(compile(ast.Module(body=[callback], type_ignores=[]), "<callback>", "exec"), namespace)
    namespace["_start_service"]()
    manager.open_play_workspace.assert_called_once_with()
    manager.open_experimental_demo.assert_not_called()


def test_local_service_manager_open_experimental_demo_uses_launcher_deep_link() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    with (
        patch.object(manager, "_process", object()),
        patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True),
    ):
        assert manager.open_experimental_demo() is True

    assert manager.experimental_demo_url.endswith(DEFAULT_EXPERIMENTAL_DEMO_PATH)
    assert opened_urls == [manager.experimental_demo_boot_url]


def test_local_service_manager_open_experimental_demo_fresh_uses_fresh_bypass_deep_link() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    with (
        patch.object(manager, "_process", object()),
        patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True),
    ):
        assert manager.open_experimental_demo(fresh=True) is True

    assert opened_urls == [manager.experimental_demo_fresh_boot_url]


def test_local_service_manager_open_experimental_demo_live_beta_uses_launcher_deep_link() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    with (
        patch.object(manager, "_process", object()),
        patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True),
    ):
        assert manager.open_experimental_demo(live_beta=True) is True

    assert opened_urls == [manager.experimental_live_beta_boot_url]


def test_local_service_manager_open_experimental_demo_live_beta_can_target_midnight_archive() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    with (
        patch.object(manager, "_process", object()),
        patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True),
    ):
        assert (
            manager.open_experimental_demo(
                live_beta=True,
                scenario_template=MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE,
            )
            is True
        )

    assert opened_urls == [manager.experimental_midnight_archive_live_beta_boot_url]


def test_local_service_manager_refuses_unknown_external_demo_service() -> None:
    opened_urls: list[str] = []
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=lambda url: opened_urls.append(url) or True,
    )

    with patch("coc_runner.internal_local_launcher.probe_healthz", return_value=True):
        assert manager.open_experimental_demo(fresh=True) is False

    assert opened_urls == []
    assert "未打开或复用未知服务" not in manager.snapshot().last_error
    assert "未打开 demo boot URL" in manager.snapshot().last_error


def test_local_service_manager_open_experimental_demo_requires_running_service() -> None:
    opened_urls: list[str] = []

    def fake_opener(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=Path(sys.executable),
        browser_opener=fake_opener,
    )

    with patch("coc_runner.internal_local_launcher.probe_healthz", return_value=False):
        assert manager.open_experimental_demo() is False

    assert opened_urls == []
    assert "请先启动本地应用后再打开 experimental AI demo" in manager.snapshot().last_error


def test_launcher_cli_smoke_json_uses_real_entry() -> None:
    run_dir = _make_run_dir()
    port = _find_free_port()
    db_path = run_dir / "launcher-cli-smoke.db"
    env = os.environ.copy()
    env["COC_RUNNER_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    try:
        result = subprocess.run(
            [
                str(Path(sys.executable)),
                "-m",
                "coc_runner.internal_local_launcher",
                "--smoke-json",
                "--project-root",
                str(PROJECT_ROOT),
                "--service-python",
                str(Path(sys.executable)),
                "--port",
                str(port),
            ],
            cwd=PROJECT_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )

        assert result.returncode == 0, result.stderr or result.stdout
        payload = json.loads(result.stdout)
        assert payload["mode"] == "smoke-json"
        assert payload["success"] is True
        assert payload["status_after_start"] == "running"
        assert payload["status_after_stop"] == "not_running"
        assert payload["browser_urls"] == [payload["experimental_demo_url"]]
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_launcher_cli_smoke_json_can_write_output_file() -> None:
    run_dir = _make_run_dir()
    port = _find_free_port()
    db_path = run_dir / "launcher-cli-smoke-file.db"
    smoke_output = run_dir / "smoke-output.json"
    env = os.environ.copy()
    env["COC_RUNNER_DB_URL"] = f"sqlite:///{db_path.as_posix()}"
    try:
        result = subprocess.run(
            [
                str(Path(sys.executable)),
                "-m",
                "coc_runner.internal_local_launcher",
                "--smoke-json",
                "--project-root",
                str(PROJECT_ROOT),
                "--service-python",
                str(Path(sys.executable)),
                "--port",
                str(port),
                "--smoke-output-file",
                str(smoke_output),
            ],
            cwd=PROJECT_ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=30,
        )

        assert result.returncode == 0, result.stderr or result.stdout
        assert smoke_output.exists() is True
        payload = json.loads(smoke_output.read_text(encoding="utf-8"))
        assert payload["success"] is True
        assert payload["browser_urls"] == [payload["experimental_demo_url"]]
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


def test_local_service_manager_start_failure_surfaces_error() -> None:
    run_dir = _make_run_dir()
    manager = LocalServiceManager(
        project_root=PROJECT_ROOT,
        service_python=run_dir / "missing-python.exe",
    )

    try:
        assert manager.start() is False
        snapshot = manager.snapshot()
        assert snapshot.status == "failed"
        assert "未找到项目虚拟环境解释器" in snapshot.last_error
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
