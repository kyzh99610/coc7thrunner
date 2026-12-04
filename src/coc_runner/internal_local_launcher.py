from __future__ import annotations

import argparse
import json
import os
import queue
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Literal, Mapping
from urllib.parse import quote, unquote
from uuid import uuid4

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.infrastructure.database import require_independent_sqlite_file, sqlite_database_file
from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError,
    CampaignRestorePreview,
    create_campaign_backup,
    export_campaign_bundle,
    prepare_campaign_restore,
)


DEFAULT_HOST = "127.0.0.1"
LOOPBACK_LAUNCHER_HOSTS = frozenset({"127.0.0.1", "localhost"})
DEFAULT_PORT = 8000
DEFAULT_WEB_PATH = "/app/sessions"
DEFAULT_EXPERIMENTAL_DEMO_PATH = "/app/experimental-ai-demo"
DEFAULT_EXPERIMENTAL_DEMO_BOOT_QUERY = "?demo_boot=1"
DEFAULT_EXPERIMENTAL_DEMO_FRESH_BOOT_QUERY = "?demo_boot=1&fresh=1"
DEFAULT_EXPERIMENTAL_LIVE_BETA_BOOT_QUERY = "?demo_boot=1&fresh=1&live_beta=1"
MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE = "midnight_archive"
FOG_HARBOR_SCENARIO_TEMPLATE = "fog_harbor_bells"
DEFAULT_HEALTH_PATH = "/healthz"
MAX_LOG_LINES = 200
ENV_PROBE_TIMEOUT_SECONDS = 15.0
HEALTHCHECK_TIMEOUT_SECONDS = 0.5
STARTUP_TIMEOUT_SECONDS = 15.0
PROJECT_ROOT_SENTINEL = Path("src") / "coc_runner" / "main.py"
DEFAULT_ELECTRON_ENTRY_DIR = Path("desktop") / "electron"
DEFAULT_ELECTRON_RUNTIME_SPEC = "electron@41.1.1"
DEFAULT_LAUNCHER_DEMO_DB = (
    Path("build-artifacts") / "local-launcher" / "coc_runner-launcher-demo.db"
)
DEFAULT_LAUNCHER_CAMPAIGN_DB = Path("local-data") / "campaigns.sqlite"
LauncherStorageMode = Literal["demo", "campaign"]
LOCAL_ELECTRON_BINARY = (
    DEFAULT_ELECTRON_ENTRY_DIR
    / "node_modules"
    / ".bin"
    / ("electron.cmd" if os.name == "nt" else "electron")
)
FATAL_ERROR_LOG_NAME = "internal-local-launcher-fatal.log"
FATAL_ERROR_TITLE = "CoC Runner Internal Local Launcher"
_UNSET = object()


def build_player_gateway_command(*, service_python: Path, project_root: Path, settings: LanInvestigatorAccess,
                                 certificate: Path, key: Path) -> list[str]:
    prefix = [str(service_python)] if _uses_embedded_runtime(service_python) else [
        str(service_python), "-m", "coc_runner.internal_local_launcher",
    ]
    return [*prefix, "--runtime-player-gateway", "--project-root", str(project_root), "--host", settings.host,
            "--port", str(settings.port), "--player-session", settings.session_id,
            "--player-tls-cert", str(certificate), "--player-tls-key", str(key)]

_PYTHON_INFO_SCRIPT = """
import json
import sys

print(json.dumps({
    "python_version": sys.version.split()[0],
    "python_executable": sys.executable,
}, ensure_ascii=False))
""".strip()

_APP_PROBE_SCRIPT = """
import json
import uvicorn

from coc_runner.config import get_settings
from coc_runner.main import create_app

settings = get_settings()
create_app(settings)

print(json.dumps({
    "app_entry": "coc_runner.main:create_app",
    "app_importable": True,
    "uvicorn_available": True,
    "local_llm_enabled": settings.local_llm_enabled,
    "local_llm_base_url": settings.local_llm_base_url,
    "local_llm_model": settings.local_llm_runtime_model,
    "dice_backend_mode": settings.dice_backend_mode,
}, ensure_ascii=False))
""".strip()


@dataclass(slots=True)
class EnvironmentSnapshot:
    project_root: Path
    service_python: Path
    bundled_python: Path
    python_available: bool = False
    python_version: str = ""
    python_executable: str = ""
    app_entry: str = "coc_runner.main:create_app"
    app_importable: bool = False
    uvicorn_available: bool = False
    local_llm_enabled: bool = False
    local_llm_base_url: str = ""
    local_llm_model: str = ""
    dice_backend_mode: str = ""
    error: str = ""
    embedded_runtime: bool = False

    @property
    def llm_summary(self) -> str:
        if not self.local_llm_enabled:
            return "未启用"
        base_url = self.local_llm_base_url or "未配置"
        model = self.local_llm_model or "未配置"
        return f"已启用 | base_url={base_url} | model={model}"


@dataclass(slots=True)
class LauncherSnapshot:
    status: str
    status_text: str
    url: str
    port: int
    last_error: str
    owns_process: bool
    logs: list[str] = field(default_factory=list)
    environment: EnvironmentSnapshot | None = None
    storage_mode: LauncherStorageMode | None = None


def _campaign_restore_is_available(snapshot: LauncherSnapshot) -> bool:
    # A failed startup remains visible after its process has exited.
    return not snapshot.owns_process and snapshot.status in {"not_running", "failed"}


def _campaign_open_problem(snapshot: LauncherSnapshot) -> str:
    if snapshot.owns_process:
        if snapshot.status == "running" and snapshot.storage_mode == "campaign":
            return "本地团已启动，但未能打开浏览器。请检查默认浏览器，再点一次本地团按钮。"
        return "本地团服务尚未就绪。请停止本地服务后再重试。"
    if snapshot.status == "running_external":
        return "检测到其他本地服务，本次未复用它。请关闭其他启动器后重试。"
    diagnostic = snapshot.last_error.casefold()
    if "file is not a database" in diagnostic or "database disk image is malformed" in diagnostic:
        return "无法读取本地团存档。请点下方「从备份恢复」核对可用备份；确认前不会替换原存档。"
    return "未能打开本地团。请先「检查环境」；如需找回已有存档，可点下方「从备份恢复」。"


@dataclass(frozen=True, slots=True)
class LauncherPrimaryActionUX:
    action_id: str
    label_zh: str
    label_en: str
    recommended_when: str
    safety_note: str

    def as_payload(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class LauncherUXAudit:
    launcher_ux_audit_present: bool
    launcher_ux_audit_id: str = "internal_launcher_ux_audit_v1"
    launcher_ux_status: str = "needs_human_facing_polish"
    current_ui_character: str = "internal_debug_tool"
    target_ui_character: str = "local_kp_launcher"
    primary_actions: tuple[LauncherPrimaryActionUX, ...] = field(default_factory=tuple)
    secondary_actions: tuple[str, ...] = field(default_factory=tuple)
    status_cards: tuple[str, ...] = field(default_factory=tuple)
    advanced_diagnostics_default_collapsed: bool = True
    raw_urls_default_collapsed: bool = True
    recommended_next_action: str = "准备长期游玩请点：创建本地团"
    copy_style: str = "Chinese-first with short English labels"
    forbidden_ui_changes: tuple[str, ...] = field(default_factory=tuple)
    provider_call_made: bool = False
    command_executed: bool = False
    automatic_retry_used: bool = False
    background_worker_started: bool = False
    production_db_touched: bool = False
    canonical_state_mutated: bool = False
    review_enqueued: bool = False
    table_loop_used: bool = False
    behavior_memory_updated: bool = False
    exe_rebuilt: bool = False
    file_export_performed: bool = False
    file_copy_performed: bool = False
    archive_created: bool = False
    upload_performed: bool = False
    email_sent: bool = False
    filesystem_search_performed: bool = False
    m5_or_future_executor_work_authorized_now: bool = False
    executor_implementation_present: bool = False
    public_safe: bool = True
    dev_only: bool = True
    not_authoritative: bool = True

    def as_payload(self) -> dict[str, object]:
        payload = asdict(self)
        payload["primary_actions"] = [
            action.as_payload() for action in self.primary_actions
        ]
        payload["secondary_actions"] = list(self.secondary_actions)
        payload["status_cards"] = list(self.status_cards)
        payload["forbidden_ui_changes"] = list(self.forbidden_ui_changes)
        return payload


def build_internal_launcher_ux_audit() -> LauncherUXAudit:
    return LauncherUXAudit(
        launcher_ux_audit_present=True,
        primary_actions=(
            LauncherPrimaryActionUX(
                action_id="new_campaign",
                label_zh="创建本地团",
                label_en="New Campaign",
                recommended_when="准备长期游玩时",
                safety_note="保存在独立的本地团存档；不会混入试玩数据",
            ),
            LauncherPrimaryActionUX(
                action_id="continue_campaign",
                label_zh="继续本地团",
                label_en="Continue Campaign",
                recommended_when="已有本地团存档时",
                safety_note="重新打开已保存的会话，不自动推进剧情",
            ),
            LauncherPrimaryActionUX(
                action_id="continue_demo",
                label_zh="继续当前 Demo",
                label_en="Continue Demo",
                recommended_when="已有本地 demo 会话时",
                safety_note="仅使用隔离 demo DB，不会自动执行 recovery 或 provider",
            ),
            LauncherPrimaryActionUX(
                action_id="fresh_demo",
                label_zh="启动全新 Demo",
                label_en="Start Fresh Demo",
                recommended_when="第一次体验或想重置本地 demo 时",
                safety_note="在隔离 demo DB 新建会话，不触碰 production DB",
            ),
            LauncherPrimaryActionUX(
                action_id="supervised_review_shell",
                label_zh="启动人工监督试玩",
                label_en="Start Supervised Demo",
                recommended_when="需要新建一局可审查试玩时",
                safety_note="使用隔离 demo DB；AI 草稿仍需人工审查",
            ),
        ),
        secondary_actions=(
            "检查环境",
            "启动雨夜档案馆试玩",
            "停止本地服务",
        ),
        status_cards=(
            "本地服务",
            "Python 环境",
            "ASGI App",
            "端口",
            "Local LLM",
            "Dice Backend",
        ),
        forbidden_ui_changes=(
            "auto_start_provider",
            "auto_execute_recovery",
            "auto_accept_command",
            "auto_write_state",
            "auto_rebuild_exe",
        ),
    )


def build_internal_launcher_ux_audit_smoke_summary() -> dict[str, object]:
    audit = build_internal_launcher_ux_audit()
    payload = audit.as_payload()
    primary_ids = {
        str(action.get("action_id"))
        for action in payload["primary_actions"]
        if isinstance(action, dict)
    }
    unsafe_flags = (
        audit.provider_call_made,
        audit.command_executed,
        audit.automatic_retry_used,
        audit.background_worker_started,
        audit.production_db_touched,
        audit.canonical_state_mutated,
        audit.review_enqueued,
        audit.table_loop_used,
        audit.behavior_memory_updated,
        audit.exe_rebuilt,
        audit.file_export_performed,
        audit.file_copy_performed,
        audit.archive_created,
        audit.upload_performed,
        audit.email_sent,
        audit.filesystem_search_performed,
        audit.m5_or_future_executor_work_authorized_now,
        audit.executor_implementation_present,
    )
    success = all((
        audit.launcher_ux_audit_present,
        audit.launcher_ux_status == "needs_human_facing_polish",
        audit.current_ui_character == "internal_debug_tool",
        audit.target_ui_character == "local_kp_launcher",
        primary_ids == {
            "new_campaign", "continue_campaign", "continue_demo",
            "fresh_demo", "supervised_review_shell",
        },
        all(
            action.label_zh and action.label_en and action.safety_note
            for action in audit.primary_actions
        ),
        len(audit.status_cards) == 6,
        audit.advanced_diagnostics_default_collapsed,
        audit.raw_urls_default_collapsed,
        bool(audit.recommended_next_action),
        "auto_start_provider" in audit.forbidden_ui_changes,
        "auto_execute_recovery" in audit.forbidden_ui_changes,
        "auto_rebuild_exe" in audit.forbidden_ui_changes,
        not any(unsafe_flags),
    ))
    return {
        "success": success,
        **payload,
        "forbidden_hits": [],
    }


def render_internal_launcher_ux_audit_smoke_markdown(
    payload: Mapping[str, object],
) -> str:
    primary_actions = payload.get("primary_actions")
    action_lines = []
    if isinstance(primary_actions, list):
        for action in primary_actions:
            if isinstance(action, dict):
                action_lines.append(
                    f"- {action.get('label_zh')} / {action.get('label_en')}: "
                    f"{action.get('safety_note')}"
                )
    return "\n".join((
        "# Internal launcher UX audit smoke", "",
        "内部启动器 UX 审计 smoke", "",
        f"success={str(bool(payload.get('success'))).lower()}",
        f"launcher_ux_status={payload.get('launcher_ux_status')}",
        f"current_ui_character={payload.get('current_ui_character')}",
        f"target_ui_character={payload.get('target_ui_character')}",
        "## Primary Actions / 主要操作",
        *action_lines,
        "## Status Cards / 状态卡片",
        *(f"- {value}" for value in payload.get("status_cards", [])),
        f"recommended_next_action={payload.get('recommended_next_action')}",
        "raw_urls_default_collapsed=true",
        "advanced_diagnostics_default_collapsed=true",
        "provider_call_made=false", "command_executed=false",
        "automatic_retry_used=false", "background_worker_started=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "exe_rebuilt=false",
        "file_export_performed=false", "file_copy_performed=false",
        "archive_created=false", "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false",
        "m5_or_future_executor_work_authorized_now=false",
        "executor_implementation_present=false",
    ))


def project_root_from_module() -> Path:
    return resolve_project_root()


def _looks_like_project_root(candidate: Path) -> bool:
    return (candidate / "pyproject.toml").exists() and (candidate / PROJECT_ROOT_SENTINEL).exists()


def resolve_project_root(
    *,
    env_project_root: str | None = None,
    executable_path: Path | None = None,
    module_path: Path | None = None,
    cwd: Path | None = None,
    frozen: bool | None = None,
) -> Path:
    resolved_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    runtime_executable = (executable_path or Path(sys.executable)).resolve()
    runtime_module = (module_path or Path(__file__)).resolve()
    runtime_cwd = (cwd or Path.cwd()).resolve()
    candidates: list[Path] = []
    if env_project_root:
        if resolved_frozen:
            return Path(env_project_root).resolve()
        candidates.append(Path(env_project_root).resolve())
    if resolved_frozen:
        return runtime_executable.parent
    if len(runtime_module.parents) >= 3:
        candidates.append(runtime_module.parents[2])
    candidates.append(runtime_cwd)
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if _looks_like_project_root(candidate):
            return candidate
    if len(runtime_module.parents) >= 3:
        return runtime_module.parents[2]
    return runtime_cwd


def default_service_python(project_root: Path) -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return project_root / ".venv" / "Scripts" / "python.exe"


def _uses_embedded_runtime(service_python: Path) -> bool:
    return bool(getattr(sys, "frozen", False)) and (
        service_python.resolve() == Path(sys.executable).resolve()
    )


def default_launcher_pythonw(project_root: Path) -> Path:
    return project_root / ".venv" / "Scripts" / "pythonw.exe"


def _campaign_restore_dialog_options(project_root: Path) -> dict[str, object]:
    project_root = project_root.resolve()
    backup_dir = project_root / "local-data" / "backups"
    start_dir = backup_dir if backup_dir.is_dir() and backup_dir.resolve() == backup_dir else project_root
    return {
        "title": "选择本地团备份或单文件备份包",
        "initialdir": str(start_dir),
        "filetypes": (
            ("本地团备份", ("*.sqlite", "*.cocsave")),
            ("本机 SQLite 备份", "*.sqlite"),
            ("CoC 单文件备份包", "*.cocsave"),
        ),
    }


def bundled_python(project_root: Path) -> Path:
    return project_root / ".tools" / "python312" / "python.exe"


def default_electron_entry(project_root: Path) -> Path:
    return project_root / DEFAULT_ELECTRON_ENTRY_DIR


def default_electron_runner() -> str:
    return "npx.cmd" if os.name == "nt" else "npx"


def local_electron_runner(project_root: Path) -> Path:
    return project_root / LOCAL_ELECTRON_BINARY


def default_launcher_demo_db_path(project_root: Path) -> Path:
    return _safe_default_launcher_db_path(project_root, DEFAULT_LAUNCHER_DEMO_DB)


def default_launcher_demo_db_url(project_root: Path) -> str:
    return f"sqlite:///{default_launcher_demo_db_path(project_root).as_posix()}"


def default_launcher_campaign_db_path(project_root: Path) -> Path:
    return _safe_default_launcher_db_path(project_root, DEFAULT_LAUNCHER_CAMPAIGN_DB)


def default_launcher_campaign_db_url(project_root: Path) -> str:
    return f"sqlite:///{default_launcher_campaign_db_path(project_root).as_posix()}"


def _targets_production_database(db_url: str, project_root: Path) -> bool:
    normalized = db_url.strip().replace("\\", "/").casefold()
    production_path = (project_root / "data" / "coc_runner.db").resolve()
    if (
        "/data/coc_runner.db" in normalized
        or production_path.as_posix().casefold() in normalized
    ):
        return True
    if not normalized.startswith("sqlite:///"):
        return False
    raw_path = unquote(db_url.strip()[len("sqlite:///"):].split("?", 1)[0])
    if raw_path == ":memory:":
        return False
    if len(raw_path) >= 3 and raw_path[0] == "/" and raw_path[2] == ":":
        raw_path = raw_path[1:]
    target = Path(raw_path)
    if not target.is_absolute():
        target = project_root / target
    return target.resolve() == production_path


def _safe_default_launcher_db_path(project_root: Path, relative_path: Path) -> Path:
    root = project_root.resolve()
    candidate = root / relative_path
    if candidate.is_symlink() or candidate.parent.resolve() != candidate.parent:
        raise ValueError("本地存档路径包含符号链接，已拒绝连接。")
    if candidate.resolve() == (root / "data" / "coc_runner.db").resolve():
        raise ValueError("本地存档不能指向历史 production DB。")
    require_independent_sqlite_file(candidate)
    return candidate


def build_electron_runner_command_prefix(
    *,
    project_root: Path,
    electron_runner: str | None = None,
) -> list[str]:
    if electron_runner:
        return [electron_runner, "--yes", DEFAULT_ELECTRON_RUNTIME_SPEC]
    local_runner = local_electron_runner(project_root)
    if local_runner.exists():
        return [str(local_runner)]
    return [default_electron_runner(), "--yes", DEFAULT_ELECTRON_RUNTIME_SPEC]


def build_launcher_subprocess_env(
    project_root: Path,
    base_env: Mapping[str, str] | None = None,
    *,
    storage_mode: LauncherStorageMode = "demo",
) -> dict[str, str]:
    if storage_mode not in ("demo", "campaign"):
        raise ValueError("不支持的本地存档模式。")
    env = dict(base_env or os.environ)
    src_path = str(project_root / "src")
    existing_pythonpath = env.get("PYTHONPATH", "")
    path_parts = [src_path]
    if existing_pythonpath:
        path_parts.append(existing_pythonpath)
    env["PYTHONPATH"] = os.pathsep.join(path_parts)
    temp_root = project_root / ".tmp"
    if temp_root.is_symlink() or temp_root.resolve() != temp_root:
        raise ValueError("临时目录包含符号链接，已拒绝启动。")
    temp_root.mkdir(parents=True, exist_ok=True)
    env["TMP"] = str(temp_root)
    env["TEMP"] = str(temp_root)
    configured_db_url = env.get("COC_RUNNER_DB_URL", "").strip()
    if configured_db_url and _targets_production_database(
        configured_db_url,
        project_root,
    ):
        raise ValueError(
            "Local launcher refuses to use data/coc_runner.db; "
            "provide an isolated dev/test SQLite URL instead."
        )
    if configured_db_url:
        configured_file = sqlite_database_file(configured_db_url, base_dir=project_root)
        if configured_file is not None:
            require_independent_sqlite_file(configured_file)
    if storage_mode == "campaign":
        campaign_db_url = default_launcher_campaign_db_url(project_root)
        if configured_db_url and configured_db_url != campaign_db_url:
            raise ValueError(
                "本地团不能与自定义数据库地址混用；请清除 COC_RUNNER_DB_URL 后重试。"
            )
        default_launcher_campaign_db_path(project_root).parent.mkdir(parents=True, exist_ok=True)
        env["COC_RUNNER_DB_URL"] = campaign_db_url
    elif not configured_db_url:
        demo_db_path = default_launcher_demo_db_path(project_root)
        demo_db_path.parent.mkdir(parents=True, exist_ok=True)
        env["COC_RUNNER_DB_URL"] = default_launcher_demo_db_url(project_root)
    if getattr(sys, "frozen", False) and env["COC_RUNNER_DB_URL"] not in {
        default_launcher_demo_db_url(project_root),
        default_launcher_campaign_db_url(project_root),
    }:
        raise ValueError("便携版只能使用程序目录内的本地团或独立试玩存档。")
    return env


def build_electron_live_beta_command(
    *,
    project_root: Path,
    service_python: Path,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    scenario_template: str | None = None,
    electron_runner: str | None = None,
    electron_entry: Path | None = None,
    base_env: Mapping[str, str] | None = None,
) -> tuple[list[str], dict[str, str], Path]:
    host = require_loopback_launcher_host(host)
    entry = (electron_entry or default_electron_entry(project_root)).resolve()
    env = build_launcher_subprocess_env(project_root, base_env)
    env["COC_RUNNER_ELECTRON_SERVICE_PYTHON"] = str(service_python)
    env["COC_RUNNER_ELECTRON_HOST"] = host
    env["COC_RUNNER_ELECTRON_PORT"] = str(port)
    command = [
        *build_electron_runner_command_prefix(
            project_root=project_root,
            electron_runner=electron_runner,
        ),
        str(entry),
    ]
    if scenario_template:
        command.extend(["--scenario-template", scenario_template])
    return command, env, entry


def build_service_command(
    *,
    service_python: Path,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    project_root: Path | None = None,
    storage_mode: LauncherStorageMode = "demo",
) -> list[str]:
    host = require_loopback_launcher_host(host)
    if _uses_embedded_runtime(service_python):
        if project_root is None:
            raise ValueError("Embedded service requires a data directory.")
        return [
            str(service_python), "--runtime-service",
            "--project-root", str(project_root.resolve()),
            "--runtime-storage-mode", storage_mode,
            "--host", host, "--port", str(port),
        ]
    return [
        str(service_python),
        "-m",
        "uvicorn",
        "coc_runner.main:create_app",
        "--factory",
        "--host",
        host,
        "--port",
        str(port),
    ]


def require_loopback_launcher_host(host: str) -> str:
    normalized = host.strip().lower().rstrip(".")
    if normalized not in LOOPBACK_LAUNCHER_HOSTS:
        raise ValueError("Local launcher host must be a loopback address.")
    return normalized


def _run_json_probe(
    *,
    service_python: Path,
    script: str,
    project_root: Path,
    env: Mapping[str, str],
    timeout_seconds: float,
) -> tuple[dict[str, object] | None, str]:
    if _uses_embedded_runtime(service_python):
        return _run_embedded_probe(
            service_python=service_python, script=script,
            project_root=project_root, env=env, timeout_seconds=timeout_seconds,
        )
    try:
        result = subprocess.run(
            [str(service_python), "-c", script],
            cwd=project_root,
            env=dict(env),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
            check=False,
        )
    except OSError as exc:
        return None, str(exc)
    except subprocess.TimeoutExpired:
        return None, f"环境探测超时（>{timeout_seconds:.0f}s）"
    combined_error = _tail_error_text(result.stderr, result.stdout)
    if result.returncode != 0:
        return None, combined_error or f"环境探测失败，退出码 {result.returncode}"
    stdout_text = result.stdout.strip()
    if not stdout_text:
        return None, "环境探测没有返回任何输出"
    try:
        return json.loads(stdout_text), ""
    except json.JSONDecodeError:
        return None, f"环境探测返回了非 JSON 输出：{stdout_text}"


def _run_embedded_probe(
    *, service_python: Path, script: str, project_root: Path,
    env: Mapping[str, str], timeout_seconds: float,
) -> tuple[dict[str, object] | None, str]:
    kinds = {_PYTHON_INFO_SCRIPT: "python", _APP_PROBE_SCRIPT: "app"}
    if script not in kinds:
        return None, "不支持的内置环境检查。"
    with tempfile.NamedTemporaryFile(
        dir=project_root / ".tmp", suffix=".json", delete=False,
    ) as output:
        output_path = Path(output.name)
    try:
        result = subprocess.run(
            [str(service_python), "--runtime-probe", kinds[script],
             "--project-root", str(project_root),
             "--runtime-output", str(output_path)],
            cwd=project_root, env=dict(env), capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=timeout_seconds, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode != 0:
            return None, _tail_error_text(result.stderr, result.stdout) or "内置环境检查失败。"
        payload = json.loads(output_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return None, "内置环境检查结果无效。"
        return payload, ""
    except subprocess.TimeoutExpired:
        return None, "内置环境检查超时。"
    except (OSError, ValueError):
        return None, "未能读取内置环境检查结果。"
    finally:
        output_path.unlink(missing_ok=True)


def collect_environment_snapshot(
    *,
    project_root: Path,
    env: Mapping[str, str] | None = None,
    service_python: Path | None = None,
) -> EnvironmentSnapshot:
    resolved_project_root = project_root.resolve()
    resolved_service_python = (service_python or default_service_python(resolved_project_root)).resolve()
    snapshot = EnvironmentSnapshot(
        project_root=resolved_project_root,
        service_python=resolved_service_python,
        bundled_python=bundled_python(resolved_project_root),
        embedded_runtime=_uses_embedded_runtime(resolved_service_python),
    )
    if not resolved_service_python.exists():
        snapshot.error = f"未找到项目虚拟环境解释器：{resolved_service_python}"
        return snapshot
    probe_env = build_launcher_subprocess_env(resolved_project_root, env)
    python_info, python_error = _run_json_probe(
        service_python=resolved_service_python,
        script=_PYTHON_INFO_SCRIPT,
        project_root=resolved_project_root,
        env=probe_env,
        timeout_seconds=ENV_PROBE_TIMEOUT_SECONDS,
    )
    if python_info is None:
        snapshot.error = python_error
        return snapshot
    snapshot.python_available = True
    snapshot.python_version = str(python_info.get("python_version") or "")
    snapshot.python_executable = str(python_info.get("python_executable") or "")
    app_info, app_error = _run_json_probe(
        service_python=resolved_service_python,
        script=_APP_PROBE_SCRIPT,
        project_root=resolved_project_root,
        env=probe_env,
        timeout_seconds=ENV_PROBE_TIMEOUT_SECONDS,
    )
    if app_info is None:
        snapshot.error = app_error
        return snapshot
    snapshot.app_entry = str(app_info.get("app_entry") or snapshot.app_entry)
    snapshot.app_importable = bool(app_info.get("app_importable"))
    snapshot.uvicorn_available = bool(app_info.get("uvicorn_available"))
    snapshot.local_llm_enabled = bool(app_info.get("local_llm_enabled"))
    snapshot.local_llm_base_url = str(app_info.get("local_llm_base_url") or "")
    snapshot.local_llm_model = str(app_info.get("local_llm_model") or "")
    snapshot.dice_backend_mode = str(app_info.get("dice_backend_mode") or "")
    return snapshot


def _campaign_restore_confirmation_text(preview: CampaignRestorePreview) -> str:
    if not preview.current_exists:
        current = "当前本地团目录还没有本地团存档。恢复会在此目录新建存档，不会修改备份文件。"
    elif preview.current_session_count is None:
        current = "当前存档无法完整读取；恢复前会先原样保留副本。"
    else:
        current = f"当前存档有 {preview.current_session_count} 个会话；恢复前会先备份。"
    file_name = " ".join(preview.source_name.split())[:120]
    recent = "、".join(preview.recent_scenario_titles) or "无"
    return (
        f"已校验：{file_name}\n"
        f"恢复后将有 {preview.session_count} 个会话。最近记录：{recent}\n"
        f"{current}\n"
        "同一团在本机已经换过的角色凭证不会因恢复旧进度而重新启用。\n\n"
        "确定用这份备份恢复吗？"
    )


def probe_healthz(health_url: str, *, timeout_seconds: float = HEALTHCHECK_TIMEOUT_SECONDS) -> bool:
    try:
        with urllib.request.urlopen(health_url, timeout=timeout_seconds) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return response.status == 200 and payload.get("status") == "ok"
    except (
        urllib.error.URLError,
        TimeoutError,
        json.JSONDecodeError,
        ValueError,
        OSError,
    ):
        return False


def _tail_error_text(stderr_text: str, stdout_text: str, *, line_limit: int = 8) -> str:
    combined = "\n".join(
        line.strip()
        for line in (stderr_text.splitlines() + stdout_text.splitlines())
        if line.strip()
    )
    if not combined:
        return ""
    lines = combined.splitlines()
    return "\n".join(lines[-line_limit:])


def _find_free_port(host: str = DEFAULT_HOST) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def select_launcher_demo_port(
    *,
    host: str,
    preferred_port: int,
    owns_process: bool,
    health_probe: Callable[[str], bool] | None = None,
) -> int:
    if owns_process:
        return preferred_port
    probe = health_probe or probe_healthz
    health_url = f"http://{host}:{preferred_port}{DEFAULT_HEALTH_PATH}"
    if not probe(health_url):
        return preferred_port
    return _find_free_port(host)


def _environment_snapshot_payload(snapshot: EnvironmentSnapshot | None) -> dict[str, object]:
    if snapshot is None:
        return {}
    return {
        "project_root": str(snapshot.project_root),
        "service_python": str(snapshot.service_python),
        "bundled_python": str(snapshot.bundled_python),
        "python_available": snapshot.python_available,
        "python_version": snapshot.python_version,
        "python_executable": snapshot.python_executable,
        "app_entry": snapshot.app_entry,
        "app_importable": snapshot.app_importable,
        "uvicorn_available": snapshot.uvicorn_available,
        "local_llm_enabled": snapshot.local_llm_enabled,
        "local_llm_base_url": snapshot.local_llm_base_url,
        "local_llm_model": snapshot.local_llm_model,
        "dice_backend_mode": snapshot.dice_backend_mode,
        "error": snapshot.error,
        "embedded_runtime": snapshot.embedded_runtime,
    }


def _fatal_error_log_path(project_root: Path | None = None) -> Path:
    resolved_project_root = (project_root or project_root_from_module()).resolve()
    temp_root = resolved_project_root / ".tmp"
    temp_root.mkdir(parents=True, exist_ok=True)
    return temp_root / FATAL_ERROR_LOG_NAME


def _should_surface_windowed_fatal_error(
    *,
    frozen: bool | None = None,
    stdout: object = _UNSET,
    stderr: object = _UNSET,
) -> bool:
    resolved_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    resolved_stdout = sys.stdout if stdout is _UNSET else stdout
    resolved_stderr = sys.stderr if stderr is _UNSET else stderr
    return resolved_frozen and (resolved_stdout is None or resolved_stderr is None)


def _show_native_error_dialog(title: str, message: str) -> None:
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
    except Exception:
        return


def report_fatal_launcher_error(
    exc: BaseException,
    *,
    project_root: Path | None = None,
    reporter: Callable[[str, str], None] | None = None,
) -> Path:
    log_path = _fatal_error_log_path(project_root)
    traceback_text = "".join(traceback.format_exception(exc))
    log_path.write_text(traceback_text, encoding="utf-8")
    summary = (
        "launcher 启动失败。\n\n"
        f"{exc}\n\n"
        f"详细日志：{log_path}"
    )
    (reporter or _show_native_error_dialog)(FATAL_ERROR_TITLE, summary)
    return log_path


def _emit_smoke_payload(
    payload: Mapping[str, object],
    *,
    output_path: Path | None = None,
) -> None:
    payload_text = json.dumps(payload, ensure_ascii=True)
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(payload_text, encoding="utf-8")
    if sys.stdout is not None:
        print(payload_text)


class LocalServiceManager:
    def __init__(
        self,
        *,
        project_root: Path | None = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        service_python: Path | None = None,
        base_env: Mapping[str, str] | None = None,
        browser_opener: Callable[[str], bool] | None = None,
    ) -> None:
        self.project_root = (project_root or project_root_from_module()).resolve()
        self.host = require_loopback_launcher_host(host)
        self.port = port
        self.service_python = (service_python or default_service_python(self.project_root)).resolve()
        self.base_env = dict(base_env or os.environ)
        self.browser_opener = browser_opener or webbrowser.open
        self._process: subprocess.Popen[str] | None = None
        self._active_storage_mode: LauncherStorageMode | None = None
        self._log_thread: threading.Thread | None = None
        self._log_queue: queue.Queue[str] = queue.Queue()
        self._log_lines: list[str] = []
        self._status = "not_running"
        self._status_text = "未启动"
        self._last_error = ""
        self._environment_snapshot: EnvironmentSnapshot | None = None
        self.refresh_environment()
        if probe_healthz(self.health_url):
            self._status = "running_external"
            self._status_text = "已运行（外部）"

    @property
    def web_url(self) -> str:
        return f"http://{self.host}:{self.port}{DEFAULT_WEB_PATH}"

    @property
    def experimental_demo_url(self) -> str:
        return f"http://{self.host}:{self.port}{DEFAULT_EXPERIMENTAL_DEMO_PATH}"

    def build_experimental_demo_boot_url(
        self,
        *,
        fresh: bool = False,
        live_beta: bool = False,
        scenario_template: str | None = None,
    ) -> str:
        if live_beta:
            query = DEFAULT_EXPERIMENTAL_LIVE_BETA_BOOT_QUERY
        else:
            query = (
                DEFAULT_EXPERIMENTAL_DEMO_FRESH_BOOT_QUERY
                if fresh
                else DEFAULT_EXPERIMENTAL_DEMO_BOOT_QUERY
            )
        if scenario_template:
            query += "&scenario_template=" + quote(str(scenario_template), safe="")
        return f"{self.experimental_demo_url}{query}"

    @property
    def experimental_demo_boot_url(self) -> str:
        return self.build_experimental_demo_boot_url()

    @property
    def experimental_demo_fresh_boot_url(self) -> str:
        return self.build_experimental_demo_boot_url(fresh=True)

    @property
    def play_loop_setup_url(self) -> str:
        return (
            f"http://{self.host}:{self.port}/app/setup"
            f"?scenario_template={FOG_HARBOR_SCENARIO_TEMPLATE}"
        )

    @property
    def experimental_live_beta_boot_url(self) -> str:
        return self.build_experimental_demo_boot_url(live_beta=True)

    @property
    def experimental_midnight_archive_live_beta_boot_url(self) -> str:
        return self.build_experimental_demo_boot_url(
            live_beta=True,
            scenario_template=MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE,
        )

    @property
    def health_url(self) -> str:
        return f"http://{self.host}:{self.port}{DEFAULT_HEALTH_PATH}"

    def snapshot(self) -> LauncherSnapshot:
        return LauncherSnapshot(
            status=self._status,
            status_text=self._status_text,
            url=self.experimental_demo_boot_url,
            port=self.port,
            last_error=self._last_error,
            owns_process=self._process is not None,
            logs=list(self._log_lines),
            environment=self._environment_snapshot,
            storage_mode=self._active_storage_mode,
        )

    def refresh_environment(self) -> EnvironmentSnapshot:
        self._environment_snapshot = collect_environment_snapshot(
            project_root=self.project_root,
            env=self.base_env,
            service_python=self.service_python,
        )
        return self._environment_snapshot

    def start(self, *, storage_mode: LauncherStorageMode = "demo") -> bool:
        if storage_mode not in ("demo", "campaign"):
            self._last_error = "不支持的本地存档模式。"
            return False
        self.poll()
        if self._process is not None:
            if self._active_storage_mode == storage_mode:
                return False
            if not self.stop():
                return False
        selected_port = select_launcher_demo_port(
            host=self.host,
            preferred_port=self.port,
            owns_process=False,
        )
        if selected_port != self.port:
            self.port = selected_port
            self._status = "not_running"
            self._status_text = "已切换隔离端口"
            self._last_error = "检测到未知本地服务；launcher 已改用新的隔离端口。"
        if probe_healthz(self.health_url):
            self._status = "running_external"
            self._status_text = "已运行（外部）"
            self._last_error = "无法取得安全的隔离端口；未打开或复用未知服务。"
            return False
        snapshot = self.refresh_environment()
        if not snapshot.python_available or not snapshot.app_importable or not snapshot.uvicorn_available:
            self._status = "failed"
            self._status_text = "启动失败"
            self._last_error = snapshot.error or "当前环境未通过基础检查。"
            return False
        self._last_error = ""
        self._status = "starting"
        self._status_text = "启动中"
        self._log_lines.clear()
        self._drain_log_queue()
        command = build_service_command(
            service_python=self.service_python,
            host=self.host,
            port=self.port,
            project_root=self.project_root,
            storage_mode=storage_mode,
        )
        try:
            child_env = build_launcher_subprocess_env(
                self.project_root, self.base_env, storage_mode=storage_mode
            )
            self._process = subprocess.Popen(
                command,
                cwd=self.project_root,
                env=child_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, ValueError) as exc:
            self._status = "failed"
            self._status_text = "启动失败"
            self._last_error = str(exc)
            self._process = None
            return False
        self._active_storage_mode = storage_mode
        self._start_log_thread()
        return True

    def stop(self) -> bool:
        self.poll()
        if self._process is None:
            if probe_healthz(self.health_url):
                self._status = "running_external"
                self._status_text = "已运行（外部）"
                self._last_error = "当前服务不是由 launcher 启动，无法从此窗口停止。"
            else:
                self._status = "not_running"
                self._status_text = "未启动"
            return False
        self._status = "stopping"
        self._status_text = "停止中"
        process = self._process
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
        self._close_process_output(process)
        self._process = None
        self._active_storage_mode = None
        self._drain_log_queue()
        if probe_healthz(self.health_url):
            self._status = "failed"
            self._status_text = "停止失败"
            self._last_error = "服务进程已退出，但健康检查仍然存活。"
            return False
        self._status = "not_running"
        self._status_text = "未启动"
        self._last_error = ""
        return True

    def open_browser(self) -> bool:
        return self._open_url(self.web_url)

    def open_campaign_workspace(self, *, new_session: bool = False) -> bool:
        snapshot = self.poll()
        if snapshot.storage_mode != "campaign" or not snapshot.owns_process:
            self._last_error = "当前未运行本地团服务；请先选择创建或继续本地团。"
            return False
        if snapshot.status != "running":
            self._last_error = "本地团服务尚未就绪，请稍后重试。"
            return False
        destination = "/app/setup" if new_session else DEFAULT_WEB_PATH
        return self._open_url(f"http://{self.host}:{self.port}{destination}")

    def open_play_loop_setup(self) -> bool:
        return self.open_play_workspace(new_session=True)

    def open_play_workspace(self, *, new_session: bool = False) -> bool:
        if not probe_healthz(self.health_url):
            self.poll()
            self._last_error = "当前服务未运行；请先启动本地应用后再打开跑团工作区。"
            return False
        if self._process is None:
            self._status = "running_external"
            self._status_text = "已运行（外部）"
            self._last_error = "检测到非 launcher 持有的本地服务；为保护 DB，未打开跑团入口。"
            return False
        return self._open_url(self.play_loop_setup_url if new_session else self.web_url)

    def open_experimental_demo(
        self,
        *,
        fresh: bool = False,
        live_beta: bool = False,
        scenario_template: str | None = None,
    ) -> bool:
        if self._active_storage_mode == "campaign":
            self._last_error = "本地团运行中；请先切换到 Demo，再打开实验入口。"
            return False
        if not probe_healthz(self.health_url):
            self.poll()
            self._last_error = "当前服务未运行；请先启动本地应用后再打开 experimental AI demo。"
            return False
        if self._process is None:
            self._status = "running_external"
            self._status_text = "已运行（外部）"
            self._last_error = (
                "检测到非 launcher 持有的本地服务；为保护 DB，未打开 demo boot URL。"
            )
            return False
        return self._open_url(
            self.build_experimental_demo_boot_url(
                fresh=fresh,
                live_beta=live_beta,
                scenario_template=scenario_template,
            )
        )

    def launch_electron_live_beta(self, *, scenario_template: str | None = None) -> bool:
        if _uses_embedded_runtime(self.service_python):
            self._last_error = "便携版使用浏览器工作区；不包含可选的 Electron 开发工具。"
            return False
        if self._active_storage_mode == "campaign":
            self._last_error = "本地团运行中；请先停止本地团，再启动实验 Demo。"
            return False
        electron_port = select_launcher_demo_port(
            host=self.host,
            preferred_port=self.port,
            owns_process=self._process is not None,
        )
        command, env, entry = build_electron_live_beta_command(
            project_root=self.project_root,
            service_python=self.service_python,
            host=self.host,
            port=electron_port,
            scenario_template=scenario_template,
            base_env=self.base_env,
        )
        if not entry.exists():
            self._last_error = f"当前缺少 Electron wrapper 入口：{entry}"
            return False
        try:
            subprocess.Popen(
                command,
                cwd=self.project_root,
                env=env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError as exc:
            self._last_error = str(exc)
            return False
        self._last_error = ""
        return True

    def _open_url(self, url: str) -> bool:
        try:
            return bool(self.browser_opener(url))
        except Exception as exc:  # pragma: no cover - browser failures depend on host integration
            self._last_error = str(exc)
            return False

    def wait_until_running(self, *, timeout_seconds: float = STARTUP_TIMEOUT_SECONDS) -> bool:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            if self.poll().status in {"running", "running_external"}:
                return True
            if self._status == "failed":
                return False
            time.sleep(0.1)
        self._status = "failed"
        self._status_text = "启动失败"
        self._last_error = self._last_error or "等待 /healthz 就绪超时。"
        return False

    def poll(self) -> LauncherSnapshot:
        self._drain_log_queue()
        process = self._process
        if process is None:
            if probe_healthz(self.health_url):
                self._status = "running_external"
                self._status_text = "已运行（外部）"
            elif self._status != "failed":
                self._status = "not_running"
                self._status_text = "未启动"
            return self.snapshot()
        return_code = process.poll()
        if return_code is None:
            if probe_healthz(self.health_url):
                self._status = "running"
                self._status_text = "已运行"
            else:
                self._status = "starting"
                self._status_text = "启动中"
            return self.snapshot()
        self._close_process_output(process)
        self._process = None
        self._active_storage_mode = None
        self._drain_log_queue()
        if self._status == "stopping":
            self._status = "not_running"
            self._status_text = "未启动"
            self._last_error = ""
            return self.snapshot()
        self._status = "failed"
        self._status_text = "启动失败"
        self._last_error = self._last_error or _tail_error_text("", "\n".join(self._log_lines))
        if not self._last_error:
            self._last_error = f"服务进程异常退出，退出码 {return_code}"
        return self.snapshot()

    def _start_log_thread(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return

        def _reader() -> None:
            assert process.stdout is not None
            for line in process.stdout:
                cleaned = line.rstrip()
                if cleaned:
                    self._log_queue.put(cleaned)

        thread = threading.Thread(
            target=_reader,
            name="coc-runner-launcher-log-reader",
            daemon=True,
        )
        self._log_thread = thread
        thread.start()

    def _close_process_output(self, process: subprocess.Popen[str]) -> None:
        thread = self._log_thread
        if thread is not None:
            thread.join(timeout=1.0)
        if process.stdout is not None and not process.stdout.closed:
            process.stdout.close()
        if thread is not None and thread.is_alive():
            thread.join(timeout=0.5)
        self._log_thread = None

    def _drain_log_queue(self) -> None:
        while True:
            try:
                line = self._log_queue.get_nowait()
            except queue.Empty:
                break
            self._log_lines.append(line)
        if len(self._log_lines) > MAX_LOG_LINES:
            self._log_lines = self._log_lines[-MAX_LOG_LINES:]


def run_headless_smoke(
    *,
    project_root: Path | None = None,
    service_python: Path | None = None,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    base_env: Mapping[str, str] | None = None,
) -> tuple[int, dict[str, object]]:
    selected_port = port if port > 0 else _find_free_port(host)
    opened_urls: list[str] = []

    def _capture_browser(url: str) -> bool:
        opened_urls.append(url)
        return True

    manager = LocalServiceManager(
        project_root=project_root,
        host=host,
        port=selected_port,
        service_python=service_python,
        base_env=base_env,
        browser_opener=_capture_browser,
    )
    initial_snapshot = manager.snapshot()
    payload: dict[str, object] = {
        "mode": "smoke-json",
        "project_root": str(manager.project_root),
        "service_python": str(manager.service_python),
        "host": manager.host,
        "port": manager.port,
        "web_url": manager.web_url,
        "experimental_demo_url": manager.experimental_demo_boot_url,
        "health_url": manager.health_url,
        "status_before": initial_snapshot.status,
        "status_before_text": initial_snapshot.status_text,
        "environment": _environment_snapshot_payload(initial_snapshot.environment),
        "start_called": False,
        "wait_until_running": False,
        "browser_opened": False,
        "browser_urls": [],
        "stop_called": False,
        "status_after_start": initial_snapshot.status,
        "status_after_start_text": initial_snapshot.status_text,
        "status_after_stop": initial_snapshot.status,
        "status_after_stop_text": initial_snapshot.status_text,
        "last_error": initial_snapshot.last_error,
    }
    try:
        start_called = manager.start()
        payload["start_called"] = start_called
        wait_result = manager.wait_until_running(timeout_seconds=STARTUP_TIMEOUT_SECONDS) if start_called else False
        payload["wait_until_running"] = wait_result
        running_snapshot = manager.poll()
        payload["status_after_start"] = running_snapshot.status
        payload["status_after_start_text"] = running_snapshot.status_text
        payload["last_error"] = running_snapshot.last_error
        if running_snapshot.status == "running":
            payload["browser_opened"] = manager.open_experimental_demo()
            payload["browser_urls"] = list(opened_urls)
        if manager.snapshot().owns_process:
            payload["stop_called"] = manager.stop()
        final_snapshot = manager.poll()
        payload["status_after_stop"] = final_snapshot.status
        payload["status_after_stop_text"] = final_snapshot.status_text
        payload["last_error"] = final_snapshot.last_error or str(payload["last_error"])
        success = bool(
            payload["start_called"]
            and payload["wait_until_running"]
            and payload["browser_opened"]
            and payload["stop_called"]
            and final_snapshot.status == "not_running"
        )
        payload["success"] = success
        return (0 if success else 1), payload
    finally:
        if manager.snapshot().owns_process:
            manager.stop()


def _environment_display_text(snapshot: EnvironmentSnapshot | None) -> str:
    if snapshot is None:
        return "环境检查尚未执行。"
    lines = [
        f"项目目录：{snapshot.project_root}",
        f"服务解释器：{snapshot.service_python}",
        f"Python：{'可用' if snapshot.python_available else '不可用'}"
        + (f" | version={snapshot.python_version}" if snapshot.python_version else ""),
        f"ASGI app：{'可导入' if snapshot.app_importable else '不可导入'} | entry={snapshot.app_entry}",
        f"uvicorn：{'可用' if snapshot.uvicorn_available else '不可用'}",
        f"local LLM：{snapshot.llm_summary}",
    ]
    if snapshot.dice_backend_mode:
        lines.append(f"dice backend：{snapshot.dice_backend_mode}")
    if snapshot.error:
        lines.append(f"错误：{snapshot.error}")
    return "\n".join(lines)


def build_internal_launcher_layout_model() -> dict[str, object]:
    audit = build_internal_launcher_ux_audit()
    return {
        "title": "本地跑团启动器 · CoC Runner",
        "subtitle": (
            "创建或继续你自己的本地团；也可以先试玩 Demo。"
            "关闭窗口不会删除本地团存档，AI 草稿仍需主持人审查。"
        ),
        "recommended_action_title": "推荐操作",
        "recommended_action_lines": (
            "长期游玩：创建本地团",
            "已有存档：继续本地团",
            "只想体验：启动全新 Demo",
        ),
        "campaign_group_title": "我的本地团 / Campaign",
        "primary_group_title": "试玩 / Demo",
        "scenario_group_title": "案件模板 / Scenario",
        "tools_group_title": "工具 / Tools",
        "campaign_actions": audit.primary_actions[:2],
        "primary_actions": audit.primary_actions[2:],
        "scenario_action_label": "启动雨夜档案馆试玩",
        "tool_action_labels": ("检查环境", "停止本地服务"),
        "status_cards": audit.status_cards,
        "advanced_toggle_show": "显示高级信息 / Show Advanced Info",
        "advanced_toggle_hide": "隐藏高级信息 / Hide Advanced Info",
        "advanced_default_collapsed": True,
        "raw_urls_default_collapsed": True,
        "safety_strip": (
            "本地团与 Demo 分库存放 · 不触碰 production DB · 不自动调用模型 · AI 草稿需主持人审查"
        ),
        "callback_map": {
            "new_campaign": "start_campaign_new_session",
            "continue_campaign": "start_campaign_continue",
            "continue_demo": "start_service_reuse_demo",
            "fresh_demo": "start_service_fresh_demo",
            "supervised_review_shell": "launch_electron_live_beta",
            "midnight_archive": "launch_electron_midnight_archive",
            "check_environment": "refresh_environment",
            "stop_service": "stop_service",
            "sessions_home": "open_browser",
            "recent_demo": "open_experimental_demo",
        },
        "provider_call_made": False,
        "command_executed_during_render": False,
        "background_worker_started_during_render": False,
        "production_db_touched": False,
        "canonical_state_mutated": False,
        "review_enqueued": False,
        "table_loop_used": False,
        "behavior_memory_updated": False,
        "exe_rebuilt": False,
        "file_export_performed": False,
        "file_copy_performed": False,
        "archive_created": False,
        "upload_performed": False,
        "email_sent": False,
        "filesystem_search_performed": False,
        "m5_or_future_executor_work_authorized_now": False,
        "executor_implementation_present": False,
    }


def build_internal_launcher_human_layout_smoke_summary() -> dict[str, object]:
    layout = build_internal_launcher_layout_model()
    callbacks = layout["callback_map"]
    campaign_actions = layout["campaign_actions"]
    primary_actions = layout["primary_actions"]
    success = all((
        layout["title"] == "本地跑团启动器 · CoC Runner",
        "创建或继续你自己的本地团" in str(layout["subtitle"]),
        "AI 草稿仍需主持人审查" in str(layout["subtitle"]),
        layout["recommended_action_title"] == "推荐操作",
        len(campaign_actions) == 2 if isinstance(campaign_actions, tuple) else False,
        len(primary_actions) == 3 if isinstance(primary_actions, tuple) else False,
        isinstance(callbacks, dict),
        callbacks.get("new_campaign") == "start_campaign_new_session",
        callbacks.get("continue_campaign") == "start_campaign_continue",
        callbacks.get("continue_demo") == "start_service_reuse_demo",
        callbacks.get("fresh_demo") == "start_service_fresh_demo",
        callbacks.get("supervised_review_shell") == "launch_electron_live_beta",
        len(layout["status_cards"]) == 6,
        layout["advanced_default_collapsed"] is True,
        layout["raw_urls_default_collapsed"] is True,
        bool(layout["safety_strip"]),
        not any((
            layout["provider_call_made"],
            layout["command_executed_during_render"],
            layout["background_worker_started_during_render"],
            layout["production_db_touched"],
            layout["canonical_state_mutated"],
            layout["review_enqueued"],
            layout["table_loop_used"],
            layout["behavior_memory_updated"],
            layout["exe_rebuilt"],
            layout["file_export_performed"],
            layout["file_copy_performed"],
            layout["archive_created"],
            layout["upload_performed"],
            layout["email_sent"],
            layout["filesystem_search_performed"],
            layout["m5_or_future_executor_work_authorized_now"],
            layout["executor_implementation_present"],
        )),
    ))
    public_layout = dict(layout)
    public_layout["campaign_actions"] = [
        action.as_payload() for action in campaign_actions
    ]
    public_layout["primary_actions"] = [
        action.as_payload() for action in primary_actions
    ]
    public_layout["recommended_action_lines"] = list(
        layout["recommended_action_lines"]
    )
    public_layout["tool_action_labels"] = list(layout["tool_action_labels"])
    public_layout["status_cards"] = list(layout["status_cards"])
    return {"success": success, **public_layout, "forbidden_hits": []}


def render_internal_launcher_human_layout_smoke_markdown(
    payload: Mapping[str, object],
) -> str:
    return "\n".join((
        "# Internal launcher human layout smoke", "",
        "内部启动器人类可用布局 smoke", "",
        f"success={str(bool(payload.get('success'))).lower()}",
        str(payload.get("title")),
        str(payload.get("subtitle")),
        "## 推荐操作",
        *(f"- {value}" for value in payload.get("recommended_action_lines", ())),
        f"## {payload.get('campaign_group_title')}",
        "- 创建本地团 / New Campaign",
        "- 继续本地团 / Continue Campaign",
        f"## {payload.get('primary_group_title')}",
        "- 继续当前 Demo / Continue Demo",
        "- 启动全新 Demo / Start Fresh Demo",
        "- 启动人工监督试玩 / Start Supervised Demo",
        "## 案件模板 / Scenario",
        f"- {payload.get('scenario_action_label')}",
        "## 工具 / Tools",
        *(f"- {value}" for value in payload.get("tool_action_labels", ())),
        "## 状态卡片",
        *(f"- {value}" for value in payload.get("status_cards", ())),
        "advanced_default_collapsed=true",
        "raw_urls_default_collapsed=true",
        str(payload.get("safety_strip")),
        "provider_call_made=false", "command_executed_during_render=false",
        "background_worker_started_during_render=false", "exe_rebuilt=false",
        "production_db_touched=false", "canonical_state_mutated=false",
        "review_enqueued=false", "table_loop_used=false",
        "behavior_memory_updated=false", "file_export_performed=false",
        "file_copy_performed=false", "archive_created=false",
        "upload_performed=false", "email_sent=false",
        "filesystem_search_performed=false",
        "m5_or_future_executor_work_authorized_now=false",
        "executor_implementation_present=false",
    ))


def build_launcher_status_card_values(
    snapshot: LauncherSnapshot,
) -> dict[str, str]:
    environment = snapshot.environment
    python_value = "尚未检查"
    asgi_value = "尚未检查"
    llm_value = "尚未检查"
    dice_value = "尚未检查"
    if environment is not None:
        python_value = (
            f"可用 · {environment.python_version or 'version unknown'}"
            if environment.python_available
            else "不可用"
        )
        asgi_value = "可导入" if environment.app_importable else "不可导入"
        if environment.local_llm_enabled:
            llm_value = f"已启用 · {environment.local_llm_model or 'model 未配置'}"
        else:
            llm_value = "未启用"
        dice_value = environment.dice_backend_mode or "未配置"
    return {
        "本地服务": snapshot.status_text,
        "Python 环境": python_value,
        "ASGI App": asgi_value,
        "端口": str(snapshot.port),
        "Local LLM": llm_value,
        "Dice Backend": dice_value,
    }


def run_launcher_window(
    *,
    project_root: Path | None = None,
    service_python: Path | None = None,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
) -> None:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, scrolledtext, ttk
    except ImportError as exc:  # pragma: no cover - depends on interpreter build
        raise RuntimeError("当前 Python 缺少 Tkinter，无法启动 internal local launcher。") from exc

    from coc_runner.launcher_player_gateway import (
        PlayerGatewayHandoff, PlayerGatewaySelection, handoff_player_gateway, record_player_gateway_certificate,
        select_player_gateway,
    )

    manager = LocalServiceManager(
        project_root=project_root,
        service_python=service_python,
        host=host,
        port=port,
    )
    layout = build_internal_launcher_layout_model()
    audit = build_internal_launcher_ux_audit()
    root = tk.Tk()
    root.title(str(layout["title"]))
    root.geometry("920x830")
    root.minsize(780, 640)
    root.configure(background="#171b1f")

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:  # pragma: no cover - depends on platform themes
        pass
    style.configure("Launcher.TFrame", background="#171b1f")
    style.configure(
        "LauncherTitle.TLabel",
        background="#171b1f",
        foreground="#f1dfb6",
        font=("Segoe UI", 22, "bold"),
    )
    style.configure(
        "LauncherSubtitle.TLabel",
        background="#171b1f",
        foreground="#c9ced3",
        font=("Microsoft YaHei UI", 10),
    )
    style.configure(
        "Card.TLabelframe",
        background="#242a30",
        foreground="#f1dfb6",
        borderwidth=1,
        relief="solid",
    )
    style.configure(
        "Card.TLabelframe.Label",
        background="#242a30",
        foreground="#e9c97d",
        font=("Microsoft YaHei UI", 10, "bold"),
    )
    style.configure("Card.TFrame", background="#242a30")
    style.configure(
        "CardTitle.TLabel",
        background="#242a30",
        foreground="#f3f0e8",
        font=("Microsoft YaHei UI", 10, "bold"),
    )
    style.configure(
        "CardBody.TLabel",
        background="#242a30",
        foreground="#c9ced3",
        font=("Microsoft YaHei UI", 9),
    )
    style.configure(
        "CampaignNotice.TLabel",
        background="#242a30",
        foreground="#ffc28e",
        font=("Microsoft YaHei UI", 10, "bold"),
    )
    style.configure(
        "Primary.TButton",
        font=("Microsoft YaHei UI", 10, "bold"),
        padding=(14, 10),
    )
    style.configure("Secondary.TButton", padding=(10, 7))
    style.configure(
        "Safety.TLabel",
        background="#101316",
        foreground="#9fc7a5",
        font=("Microsoft YaHei UI", 9),
        padding=(12, 8),
    )

    status_var = tk.StringVar(value=manager.snapshot().status_text)
    reuse_url_var = tk.StringVar(value=manager.experimental_demo_boot_url)
    fresh_url_var = tk.StringVar(value=manager.play_loop_setup_url)
    live_beta_url_var = tk.StringVar(value=manager.experimental_live_beta_boot_url)
    midnight_archive_live_beta_url_var = tk.StringVar(
        value=manager.experimental_midnight_archive_live_beta_boot_url
    )
    port_var = tk.StringVar(value=str(manager.port))
    error_var = tk.StringVar(value="")
    campaign_notice_var = tk.StringVar(value="")
    env_var = tk.StringVar(value=_environment_display_text(manager.snapshot().environment))
    status_card_vars = {
        label: tk.StringVar(value="尚未检查") for label in audit.status_cards
    }
    advanced_visible = tk.BooleanVar(value=False)
    player_process: subprocess.Popen[bytes] | None = None
    player_ready: Path | None = None
    player_url = tk.StringVar()
    player_status = tk.StringVar(value="未开放 · 默认只在本机主持")
    player_selection: PlayerGatewaySelection | None = None
    player_deadline = 0.0

    content_canvas = tk.Canvas(root, background="#171b1f", highlightthickness=0)
    content_scrollbar = ttk.Scrollbar(
        root, orient="vertical", command=content_canvas.yview
    )
    content_canvas.configure(yscrollcommand=content_scrollbar.set)
    content_scrollbar.pack(side="right", fill="y")
    content_canvas.pack(side="left", fill="both", expand=True)
    frame = ttk.Frame(content_canvas, padding=20, style="Launcher.TFrame")
    frame_window = content_canvas.create_window((0, 0), window=frame, anchor="nw")
    frame.bind(
        "<Configure>",
        lambda _event: content_canvas.configure(scrollregion=content_canvas.bbox("all")),
    )
    content_canvas.bind(
        "<Configure>",
        lambda event: content_canvas.itemconfigure(frame_window, width=event.width),
    )
    root.bind(
        "<MouseWheel>",
        lambda event: content_canvas.yview_scroll(-int(event.delta / 120), "units"),
    )

    header = ttk.Frame(frame, style="Launcher.TFrame")
    header.pack(fill="x")
    ttk.Label(
        header,
        text=str(layout["title"]),
        style="LauncherTitle.TLabel",
    ).pack(anchor="w")
    ttk.Label(
        header,
        text=str(layout["subtitle"]),
        style="LauncherSubtitle.TLabel",
        wraplength=840,
        justify="left",
    ).pack(anchor="w", pady=(5, 16))

    recommendation = ttk.LabelFrame(
        frame,
        text=str(layout["recommended_action_title"]),
        padding=12,
        style="Card.TLabelframe",
    )
    recommendation.pack(fill="x", pady=(0, 14))
    ttk.Label(
        recommendation,
        text="  ·  ".join(str(value) for value in layout["recommended_action_lines"]),
        style="CardBody.TLabel",
        wraplength=830,
    ).pack(anchor="w")

    campaign_frame = ttk.LabelFrame(
        frame,
        text=str(layout["campaign_group_title"]),
        padding=12,
        style="Card.TLabelframe",
    )
    campaign_frame.pack(fill="x", pady=(0, 14))
    for column, (action, new_session) in enumerate(
        zip(layout["campaign_actions"], (True, False), strict=True)
    ):
        campaign_frame.columnconfigure(column, weight=1, uniform="campaign")
        action_frame = ttk.Frame(campaign_frame, style="Card.TFrame")
        action_frame.grid(row=0, column=column, sticky="nsew", padx=5)
        ttk.Button(
            action_frame,
            text=f"{action.label_zh} / {action.label_en}",
            command=lambda fresh=new_session: _start_campaign(new_session=fresh),
            style="Primary.TButton",
        ).pack(fill="x")
        ttk.Label(
            action_frame,
            text=action.safety_note,
            style="CardBody.TLabel",
            wraplength=360,
        ).pack(anchor="w", pady=(5, 0))
    ttk.Label(
        campaign_frame,
        text="团务存档保留在本机，关闭程序后仍可继续；试玩数据与本地团分开保存。",
        style="CardBody.TLabel",
    ).grid(row=1, column=0, columnspan=2, sticky="w", padx=5, pady=(7, 0))
    campaign_notice = ttk.Label(
        campaign_frame, textvariable=campaign_notice_var, style="CampaignNotice.TLabel",
        wraplength=670, justify="left",
    )
    campaign_notice.grid(row=2, column=0, columnspan=2, sticky="w", padx=5, pady=(8, 0))
    campaign_notice.grid_remove()
    archive_tools = ttk.Frame(campaign_frame, style="Card.TFrame")
    archive_tools.grid(row=3, column=0, columnspan=2, sticky="w", padx=5, pady=(10, 0))
    ttk.Button(
        archive_tools,
        text="备份本地团",
        command=lambda: _backup_campaign(),
        style="Secondary.TButton",
    ).pack(side="left")
    ttk.Button(
        archive_tools,
        text="导出单文件备份",
        command=lambda: _export_campaign(),
        style="Secondary.TButton",
    ).pack(side="left", padx=(8, 0))
    ttk.Button(
        archive_tools,
        text="从备份恢复",
        command=lambda: _restore_campaign(),
        style="Secondary.TButton",
    ).pack(side="left", padx=(8, 0))
    ttk.Label(
        campaign_frame,
        text="备份含主持人秘密与调查员私密资料。单文件备份便于搬迁；本机 SQLite 备份需连同校验文件保存。",
        style="CardBody.TLabel",
        wraplength=800,
    ).grid(row=4, column=0, columnspan=2, sticky="w", padx=5, pady=(7, 0))
    player_controls = ttk.Frame(campaign_frame, style="Card.TFrame")
    player_controls.grid(row=5, column=0, columnspan=2, sticky="ew", padx=5, pady=(12, 0))
    ttk.Button(player_controls, text="开放局域网玩家入口…", command=lambda: _open_player_gateway(),
               style="Secondary.TButton").pack(side="left")
    ttk.Button(player_controls, text="关闭玩家入口", command=lambda: _stop_player_gateway(),
               style="Secondary.TButton").pack(side="left", padx=8)
    player_handoff = ttk.Button(player_controls, text="切换到下一场…", command=lambda: _handoff_player_gateway(),
                                style="Secondary.TButton", state="disabled")
    player_handoff.pack(side="left", padx=(0, 8))
    ttk.Label(player_controls, textvariable=player_status, style="CardBody.TLabel").pack(side="left")
    ttk.Entry(campaign_frame, textvariable=player_url, state="readonly").grid(
        row=6, column=0, columnspan=2, sticky="ew", padx=5, pady=(4, 0),
    )

    primary_frame = ttk.LabelFrame(
        frame,
        text=str(layout["primary_group_title"]),
        padding=12,
        style="Card.TLabelframe",
    )
    primary_frame.pack(fill="x", pady=(0, 14))
    for column in range(3):
        primary_frame.columnconfigure(column, weight=1, uniform="primary")
    primary_commands = (
        lambda: _start_service(),
        lambda: _start_service(fresh=True),
        lambda: _launch_electron_live_beta(),
    )
    for column, (action, command) in enumerate(
        zip(layout["primary_actions"], primary_commands, strict=True)
    ):
        action_frame = ttk.Frame(primary_frame, padding=(6, 2), style="Card.TFrame")
        action_frame.grid(row=0, column=column, sticky="nsew", padx=5)
        ttk.Button(
            action_frame,
            text=f"{action.label_zh}\n{action.label_en}",
            command=command,
            style="Primary.TButton",
        ).pack(fill="x")
        ttk.Label(
            action_frame,
            text=f"{action.recommended_when}\n{action.safety_note}",
            style="CardBody.TLabel",
            wraplength=245,
            justify="left",
        ).pack(anchor="w", pady=(7, 0))

    secondary_row = ttk.Frame(frame, style="Launcher.TFrame")
    secondary_row.pack(fill="x", pady=(0, 14))
    secondary_row.columnconfigure(0, weight=1)
    secondary_row.columnconfigure(1, weight=1)
    scenario_frame = ttk.LabelFrame(
        secondary_row,
        text=str(layout["scenario_group_title"]),
        padding=12,
        style="Card.TLabelframe",
    )
    scenario_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
    ttk.Button(
        scenario_frame,
        text=str(layout["scenario_action_label"]),
        command=lambda: _launch_electron_live_beta(
            scenario_template=MIDNIGHT_ARCHIVE_SCENARIO_TEMPLATE
        ),
        style="Secondary.TButton",
    ).pack(fill="x")
    ttk.Label(
        scenario_frame,
        text="在隔离 demo DB 新建雨夜档案馆试玩；不会写入 production DB。",
        style="CardBody.TLabel",
    ).pack(anchor="w", pady=(6, 0))
    tools_frame = ttk.LabelFrame(
        secondary_row,
        text=str(layout["tools_group_title"]),
        padding=12,
        style="Card.TLabelframe",
    )
    tools_frame.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
    ttk.Button(
        tools_frame,
        text="检查环境",
        command=lambda: _refresh_environment(),
        style="Secondary.TButton",
    ).pack(side="left", fill="x", expand=True)
    ttk.Button(
        tools_frame,
        text="停止本地服务",
        command=lambda: _stop_service(),
        style="Secondary.TButton",
    ).pack(side="left", fill="x", expand=True, padx=(8, 0))

    status_frame = ttk.LabelFrame(
        frame,
        text="环境状态 / Environment Status",
        padding=12,
        style="Card.TLabelframe",
    )
    status_frame.pack(fill="x", pady=(0, 12))
    for column in range(3):
        status_frame.columnconfigure(column, weight=1, uniform="status")
    for index, label in enumerate(audit.status_cards):
        card = ttk.Frame(status_frame, padding=9, style="Card.TFrame")
        card.grid(
            row=index // 3,
            column=index % 3,
            sticky="nsew",
            padx=4,
            pady=4,
        )
        ttk.Label(card, text=label, style="CardTitle.TLabel").pack(anchor="w")
        ttk.Label(
            card,
            textvariable=status_card_vars[label],
            style="CardBody.TLabel",
            wraplength=245,
        ).pack(anchor="w", pady=(4, 0))

    advanced_toggle = ttk.Button(
        frame,
        text=str(layout["advanced_toggle_show"]),
        command=lambda: _toggle_advanced(),
        style="Secondary.TButton",
    )
    advanced_toggle.pack(anchor="w", pady=(0, 10))

    advanced_frame = ttk.LabelFrame(
        frame,
        text="高级信息 / Advanced Info",
        padding=12,
        style="Card.TLabelframe",
    )
    url_frame = ttk.Frame(advanced_frame, style="Card.TFrame")
    url_frame.pack(fill="x")
    ttk.Label(
        url_frame,
        text="本地团存档：local-data/campaigns.sqlite。Electron supervised review shell 仅供开发试玩。",
        style="CardBody.TLabel",
        wraplength=810,
    ).pack(anchor="w", pady=(0, 6))
    for label, variable in (
        ("默认 Demo URL", reuse_url_var),
        ("全新 Demo URL", fresh_url_var),
        ("Supervised Shell URL", live_beta_url_var),
        ("雨夜档案馆 Review Shell URL", midnight_archive_live_beta_url_var),
    ):
        ttk.Label(url_frame, text=f"{label}：", style="CardTitle.TLabel").pack(
            anchor="w", pady=(5, 0)
        )
        ttk.Label(
            url_frame,
            textvariable=variable,
            style="CardBody.TLabel",
            wraplength=810,
        ).pack(anchor="w", padx=(14, 0))
    advanced_tools = ttk.Frame(advanced_frame, style="Card.TFrame")
    advanced_tools.pack(fill="x", pady=(10, 0))
    ttk.Button(
        advanced_tools,
        text="打开 Sessions 首页",
        command=lambda: _open_browser(),
    ).pack(side="left")
    ttk.Button(
        advanced_tools,
        text="重新打开最近 Demo",
        command=lambda: _open_experimental_demo(),
    ).pack(side="left", padx=(8, 0))
    ttk.Label(
        advanced_frame,
        textvariable=error_var,
        foreground="#ef8b73",
        background="#242a30",
        justify="left",
        wraplength=810,
    ).pack(anchor="w", pady=(10, 0))
    ttk.Label(
        advanced_frame,
        textvariable=env_var,
        style="CardBody.TLabel",
        justify="left",
        wraplength=810,
    ).pack(anchor="w", pady=(8, 0))

    log_frame = ttk.LabelFrame(
        advanced_frame,
        text="日志 / 错误摘要",
        padding=10,
        style="Card.TLabelframe",
    )
    log_frame.pack(fill="both", expand=True, pady=(10, 0))
    log_box = scrolledtext.ScrolledText(log_frame, height=16, wrap="word", state="disabled")
    log_box.pack(fill="both", expand=True)

    ttk.Label(
        frame,
        text=str(layout["safety_strip"]),
        style="Safety.TLabel",
        anchor="center",
    ).pack(fill="x", side="bottom", pady=(12, 0))

    def _toggle_advanced() -> None:
        if advanced_visible.get():
            advanced_frame.pack_forget()
            advanced_visible.set(False)
            advanced_toggle.configure(text=str(layout["advanced_toggle_show"]))
            return
        advanced_frame.pack(fill="both", expand=True, before=advanced_toggle)
        advanced_visible.set(True)
        advanced_toggle.configure(text=str(layout["advanced_toggle_hide"]))

    def _render_logs(lines: list[str]) -> None:
        log_box.configure(state="normal")
        log_box.delete("1.0", "end")
        log_box.insert("end", "\n".join(lines) if lines else "当前还没有日志输出。")
        log_box.see("end")
        log_box.configure(state="disabled")

    def _apply_snapshot(snapshot: LauncherSnapshot) -> None:
        mode_label = "本地团" if snapshot.storage_mode == "campaign" else "Demo"
        status_var.set(
            f"{snapshot.status_text} · {mode_label}"
            if snapshot.storage_mode else snapshot.status_text
        )
        reuse_url_var.set(snapshot.url)
        fresh_url_var.set(manager.play_loop_setup_url)
        live_beta_url_var.set(manager.experimental_live_beta_boot_url)
        midnight_archive_live_beta_url_var.set(
            manager.experimental_midnight_archive_live_beta_boot_url
        )
        port_var.set(str(snapshot.port))
        error_var.set(snapshot.last_error)
        env_var.set(_environment_display_text(snapshot.environment))
        for label, value in build_launcher_status_card_values(snapshot).items():
            status_card_vars[label].set(value)
        _render_logs(snapshot.logs)

    def _refresh_environment() -> None:
        snapshot = manager.refresh_environment()
        _apply_snapshot(manager.snapshot())
        if snapshot.error and manager.snapshot().status not in {"running", "running_external"}:
            status_var.set("环境未就绪")

    def _start_service(*, fresh: bool = False) -> None:
        started = manager.start()
        if started:
            manager.wait_until_running(timeout_seconds=STARTUP_TIMEOUT_SECONDS)
        snapshot = manager.poll()
        if snapshot.status in {"running", "running_external"}:
            if fresh:
                manager.open_play_loop_setup()
            else:
                manager.open_play_workspace()
        _apply_snapshot(manager.snapshot())

    def _set_campaign_notice(message: str) -> None:
        campaign_notice_var.set(message)
        if message:
            campaign_notice.grid()
        else:
            campaign_notice.grid_remove()

    def _start_campaign(*, new_session: bool) -> None:
        started = manager.start(storage_mode="campaign")
        if started:
            manager.wait_until_running(timeout_seconds=STARTUP_TIMEOUT_SECONDS)
        snapshot = manager.poll()
        opened = (
            snapshot.status == "running" and snapshot.storage_mode == "campaign"
            and manager.open_campaign_workspace(new_session=new_session)
        )
        _set_campaign_notice("" if opened else _campaign_open_problem(manager.snapshot()))
        _apply_snapshot(manager.snapshot())

    archive_errors = {
        "no_campaign": "还没有本地团存档。请先创建一局再备份。",
        "unsafe_campaign_path": "本地团存档路径不安全，操作已取消。",
        "unsafe_backup_path": "只能恢复本项目本地团备份目录中的文件。",
        "invalid_database": "数据库完整性检查未通过，操作已取消。",
        "invalid_session_payload": "备份中的跑团记录或恢复节点无法读取，或与存档版本不一致。操作已取消，当前存档未替换。",
        "invalid_manifest": "备份缺少有效的同名校验文件。",
        "backup_verification_failed": "备份文件与校验信息不一致，操作已取消。",
        "backup_changed_during_copy": "复制期间存档发生变化，请停止服务后重试。",
        "campaign_changed_during_copy": "保存旧存档期间文件发生变化，恢复已取消。",
        "campaign_changed_after_preview": "当前存档在核对后发生变化，未替换。请重新核对备份。",
        "backup_changed_after_preview": "选中的备份在核对后发生变化，未替换当前存档。请重新选择。",
        "restore_preview_expired": "这次恢复核对已结束。请重新选择备份。",
        "campaign_in_use": "本地团仍在运行。请先关闭其他启动器的跑团服务和局域网玩家入口，再重新核对备份。",
        "unsafe_campaign_use_file": "无法安全核对存档是否仍被使用。未替换当前存档。",
        "pending_sqlite_journal": "发现未处理的 SQLite 日志文件，请勿强行恢复。",
        "incompatible_schema": "备份与当前存档结构不兼容，恢复已取消。",
        "backup_failed": "备份未完成，请检查本地磁盘与文件权限。",
        "restore_failed": "恢复未完成；原存档未被主动删除。",
        "restored_database_invalid": "恢复后的完整性检查未通过；旧存档副本仍在备份目录。",
        "invalid_bundle": "备份包格式或内容无效，未导入任何会话。",
        "bundle_too_large": "存档超出便携备份包的容量上限。可使用“备份本地团”，并保留 SQLite 文件及同名校验文件。",
        "insufficient_archive_space": "本地磁盘空间不足。请腾出完整存档所需的空间后重试；当前跑团进度未替换。",
        "invalid_export_path": "请选择 .cocsave 格式的本地文件名。",
        "export_path_exists": "目标文件已存在，请选择新文件名，避免覆盖旧备份。",
        "export_failed": "备份包导出失败，请检查磁盘空间与文件权限。",
        "import_failed": "备份包导入失败，请检查本地备份目录权限。",
    }

    def _show_archive_error(exc: CampaignArchiveError) -> None:
        messagebox.showerror("本地团存档", archive_errors.get(str(exc), "存档操作失败。"))

    def _backup_campaign() -> None:
        try:
            backup = create_campaign_backup(manager.project_root)
        except CampaignArchiveError as exc:
            _show_archive_error(exc)
            return
        messagebox.showinfo(
            "本地团备份已创建",
            f"已保存 {backup.session_count} 个会话。\n"
            f"备份位置：{backup.path}\n"
            "同名 .json 是校验文件；转移备份时请一起保存。",
        )

    def _export_campaign() -> None:
        try:
            campaign_db = default_launcher_campaign_db_path(manager.project_root)
        except ValueError:
            _show_archive_error(CampaignArchiveError("unsafe_campaign_path"))
            return
        if not campaign_db.is_file():
            _show_archive_error(CampaignArchiveError("no_campaign"))
            return
        destination = filedialog.asksaveasfilename(
            parent=root,
            title="导出可搬迁的本地团备份",
            defaultextension=".cocsave",
            initialfile=f"coc7thrunner-{time.strftime('%Y%m%d-%H%M%S')}.cocsave",
            filetypes=(("CoC 本地团备份包", "*.cocsave"),),
        )
        if not destination:
            return
        try:
            exported = export_campaign_bundle(manager.project_root, Path(destination))
        except CampaignArchiveError as exc:
            _show_archive_error(exc)
            return
        messagebox.showinfo(
            "单文件备份已导出",
            f"备份包：{exported}\n"
            "其中包含主持人秘密与调查员私密资料，请仅在可信本地位置保存。",
            parent=root,
        )

    def _restore_campaign() -> None:
        if player_process is not None and player_process.poll() is None:
            messagebox.showwarning("请先关闭玩家入口", "恢复前请先关闭局域网玩家入口。", parent=root)
            return
        if not _campaign_restore_is_available(manager.poll()):
            messagebox.showwarning(
                "请先停止服务", "恢复前请先停止本地服务并关闭其他使用该存档的程序。", parent=root,
            )
            return
        selected = filedialog.askopenfilename(
            parent=root, **_campaign_restore_dialog_options(manager.project_root),
        )
        if not selected:
            return
        try:
            with prepare_campaign_restore(manager.project_root, Path(selected)) as preview:
                if not messagebox.askyesno(
                    "核对并恢复本地团",
                    _campaign_restore_confirmation_text(preview),
                    default=messagebox.NO,
                    parent=root,
                ):
                    return
                if ((player_process is not None and player_process.poll() is None)
                        or not _campaign_restore_is_available(manager.poll())):
                    messagebox.showwarning("服务仍在运行", "请停止本地服务和玩家入口后重新核对备份。", parent=root)
                    return
                restored = preview.restore()
        except CampaignArchiveError as exc:
            _show_archive_error(exc)
            return
        _set_campaign_notice("")
        previous = str(restored.previous_path) if restored.previous_path else "此前没有本地团存档"
        messagebox.showinfo(
            "本地团已恢复",
            f"已恢复 {restored.session_count} 个会话。\n原存档副本：{previous}\n"
            "现在可以点击“继续本地团”。",
            parent=root,
        )

    def _stop_service() -> None:
        _stop_player_gateway()
        manager.stop()
        _apply_snapshot(manager.snapshot())

    def _stop_player_gateway(message: str = "未开放 · 默认只在本机主持") -> None:
        nonlocal player_process, player_selection, player_ready
        if player_process is not None and player_process.poll() is None:
            player_process.terminate()
            try:
                player_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                player_process.kill()
                player_process.wait(timeout=5)
        if player_ready is not None:
            player_ready.unlink(missing_ok=True)
        player_process = player_ready = player_selection = None
        player_url.set("")
        player_status.set(message)
        player_handoff.configure(state="disabled")

    def _player_gateway_ready() -> bool:
        if player_process is None or player_process.poll() is not None or player_ready is None:
            return False
        try:
            return player_ready.read_text(encoding="ascii") == str(player_process.pid)
        except (OSError, UnicodeError):
            return False

    def _launch_player_gateway(selected: PlayerGatewaySelection) -> None:
        nonlocal player_process, player_ready, player_selection, player_deadline
        selected = record_player_gateway_certificate(selected)
        child_env = build_launcher_subprocess_env(manager.project_root, manager.base_env, storage_mode="campaign")
        ready_path = manager.project_root / ".tmp" / f"players-{uuid4().hex}.ready"
        child_env["COC_RUNNER_PLAYER_READY_FILE"] = str(ready_path)
        command = build_player_gateway_command(
            service_python=manager.service_python, project_root=manager.project_root, settings=selected.access,
            certificate=selected.certificate, key=selected.key,
        )
        process = subprocess.Popen(command, cwd=manager.project_root, env=child_env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        player_process, player_ready, player_selection = process, ready_path, selected
        player_deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        player_status.set("正在开启玩家入口…")

    def _open_player_gateway() -> None:
        if player_process is not None and player_process.poll() is None:
            messagebox.showinfo("玩家入口已开启", "接续当前案请选择「切换到下一场」；另开其他团须先关闭此入口。", parent=root)
            return
        local = manager.poll()
        if local.status != "running" or local.storage_mode != "campaign" or not local.owns_process:
            messagebox.showinfo("请先打开本地团", "请先用此启动器创建或继续本地团，再开放玩家入口。", parent=root)
            return
        try:
            selected = select_player_gateway(root, default_launcher_campaign_db_path(manager.project_root))
            if selected is not None:
                _launch_player_gateway(selected)
        except (ValueError, OSError):
            _stop_player_gateway("未能开启 · 请核对存档、地址和证书")

    def _handoff_player_gateway() -> None:
        selected, previous_process = player_selection, player_process
        if selected is None:
            return

        def still_current() -> bool:
            local = manager.poll()
            return (player_process is previous_process and player_selection is selected and _player_gateway_ready()
                    and local.status == "running" and local.storage_mode == "campaign" and local.owns_process)

        def confirm(plan: PlayerGatewayHandoff) -> bool:
            note = (
                "已获准接续且登录仍有效的留队调查员，可在原浏览器确认进入；其他调查员仍须使用下一场加入码。"
                if plan.previous_browser_join_allowed else "调查员仍须使用下一场的各自加入码。"
            )
            return messagebox.askyesno(
                "切换局域网玩家入口",
                f"从「{plan.source_title}」切到「{plan.next_title}」。\n\n"
                f"沿用当前 HTTPS 地址和证书文件，新加入链接：\n{plan.next_gateway.access.invite_url}\n\n"
                f"旧入口会先关闭；不会开始下一场，也不会自动给角色授权。{note}",
                default="no", parent=root,
            )

        try:
            handoff_player_gateway(
                default_launcher_campaign_db_path(manager.project_root), selected,
                confirm=confirm, still_current=still_current, stop=_stop_player_gateway, start=_launch_player_gateway,
            )
        except (OSError, ValueError) as exc:
            if player_process is None:
                player_status.set("切换未完成 · 请重新核对并开启")
            message = str(exc) if isinstance(exc, ValueError) else "无法读取证书文件或启动玩家入口；请重新核对。"
            messagebox.showwarning("未能切换玩家入口", message, parent=root)

    def _open_browser() -> None:
        manager.open_browser()
        _apply_snapshot(manager.snapshot())

    def _open_experimental_demo(*, fresh: bool = False) -> None:
        manager.open_experimental_demo(fresh=fresh)
        _apply_snapshot(manager.snapshot())

    def _launch_electron_live_beta(*, scenario_template: str | None = None) -> None:
        manager.launch_electron_live_beta(scenario_template=scenario_template)
        _apply_snapshot(manager.snapshot())

    def _poll() -> None:
        current = manager.poll()
        _apply_snapshot(current)
        if player_process is not None:
            if current.status != "running" or current.storage_mode != "campaign" or not current.owns_process:
                _stop_player_gateway()
            elif player_process.poll() is not None:
                _stop_player_gateway("玩家入口已退出 · 请核对地址、端口和证书")
            elif player_selection is not None and _player_gateway_ready():
                player_url.set(player_selection.access.invite_url)
                player_status.set("已开放 · 只分享地址和各自的玩家码")
                player_handoff.configure(state="normal")
            elif time.monotonic() > player_deadline:
                _stop_player_gateway("开启超时 · 未保留玩家连接")
        root.after(300, _poll)

    def _close() -> None:
        _stop_player_gateway()
        if manager.snapshot().owns_process:
            manager.stop()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", _close)
    _apply_snapshot(manager.snapshot())
    _poll()
    root.mainloop()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="CoC Runner internal local launcher",
    )
    parser.add_argument("--project-root", type=Path, default=None)
    parser.add_argument("--service-python", type=Path, default=None)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    runtime_modes = parser.add_mutually_exclusive_group()
    runtime_modes.add_argument("--runtime-service", action="store_true", help=argparse.SUPPRESS)
    runtime_modes.add_argument("--runtime-probe", choices=("python", "app"), help=argparse.SUPPRESS)
    runtime_modes.add_argument("--runtime-player-gateway", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--runtime-output", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--runtime-storage-mode", choices=("demo", "campaign"), default="demo", help=argparse.SUPPRESS)
    parser.add_argument("--player-session", help=argparse.SUPPRESS)
    parser.add_argument("--player-tls-cert", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--player-tls-key", type=Path, help=argparse.SUPPRESS)
    parser.add_argument(
        "--smoke-json",
        action="store_true",
        help="Run the internal exe smoke path without opening the GUI window.",
    )
    parser.add_argument(
        "--smoke-output-file",
        type=Path,
        default=None,
        help="Write the smoke-json payload to a file for windowed exe validation.",
    )
    args = parser.parse_args(argv)
    try:
        if args.runtime_player_gateway:
            from coc_runner.lan_player_runtime import run_player_runtime

            if not (args.project_root and args.player_session and args.player_tls_cert and args.player_tls_key):
                raise ValueError("玩家入口缺少跑团或 HTTPS 配置。")
            if args.smoke_json or args.service_python or args.runtime_output:
                raise ValueError("无效的局域网玩家服务启动参数。")
            settings = LanInvestigatorAccess(args.player_session, args.host, args.port)
            runtime_root = args.project_root.resolve()
            certificate, key = args.player_tls_cert.resolve(), args.player_tls_key.resolve()
            child_env = build_launcher_subprocess_env(runtime_root, os.environ, storage_mode="campaign")
            os.environ.update(child_env)
            os.chdir(runtime_root)
            return run_player_runtime(settings, certificate=certificate, key=key)
        if args.player_session or args.player_tls_cert or args.player_tls_key:
            raise ValueError("玩家入口参数不能用于主持人服务。")
        if args.runtime_service or args.runtime_probe:
            host = require_loopback_launcher_host(args.host)
            if args.smoke_json or args.service_python or not 1 <= args.port <= 65535:
                raise ValueError("无效的内置服务启动参数。")
            runtime_root = (args.project_root or project_root_from_module()).resolve()
            if args.runtime_probe:
                output = args.runtime_output
                temporary_dir = runtime_root / ".tmp"
                if (
                    output is None or output.is_symlink()
                    or output.absolute().parent != temporary_dir
                    or output.resolve().parent != temporary_dir
                ):
                    raise ValueError("环境检查结果必须保存在本地临时目录。")
            child_env = build_launcher_subprocess_env(
                runtime_root, os.environ, storage_mode=args.runtime_storage_mode,
            )
            os.environ.update(child_env)
            os.chdir(runtime_root)
            from coc_runner.packaged_runtime import run_packaged_runtime

            return run_packaged_runtime(
                host=host, port=args.port, probe=args.runtime_probe,
                output_path=args.runtime_output,
            )
        if args.smoke_json:
            exit_code, payload = run_headless_smoke(
                project_root=args.project_root,
                service_python=args.service_python,
                host=args.host,
                port=args.port,
                base_env=os.environ,
            )
            _emit_smoke_payload(payload, output_path=args.smoke_output_file)
            return exit_code
        run_launcher_window(
            project_root=args.project_root,
            service_python=args.service_python,
            host=args.host,
            port=args.port,
        )
        return 0
    except Exception as exc:
        if args.runtime_service or args.runtime_probe or args.runtime_player_gateway:
            report_fatal_launcher_error(
                exc, project_root=args.project_root,
                reporter=lambda _title, _message: None,
            )
            return 1
        if args.smoke_json:
            log_path = report_fatal_launcher_error(
                exc,
                project_root=args.project_root,
                reporter=lambda _title, _message: None,
            )
            payload = {
                "mode": "smoke-json",
                "success": False,
                "last_error": str(exc),
                "fatal_error_log": str(log_path),
            }
            _emit_smoke_payload(payload, output_path=args.smoke_output_file)
            return 1
        if _should_surface_windowed_fatal_error():
            report_fatal_launcher_error(exc, project_root=args.project_root)
            return 1
        raise


if __name__ == "__main__":
    raise SystemExit(main())
