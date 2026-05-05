from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ELECTRON_PACKAGE = ROOT / "desktop" / "electron" / "package.json"
ELECTRON_LOCK = ROOT / "desktop" / "electron" / "package-lock.json"
START_SCRIPT = ROOT / "scripts" / "Start-ElectronShell.ps1"
VISUAL_SCRIPT = ROOT / "scripts" / "Run-ElectronVisualSmoke.ps1"
BUILD_SCRIPT = ROOT / "scripts" / "Build-InternalLauncherExe.ps1"
RUNBOOK = ROOT / "docs" / "desktop_internal_shell.md"


def test_electron_package_pins_runtime_and_scripts() -> None:
    package = json.loads(ELECTRON_PACKAGE.read_text(encoding="utf-8"))

    assert package["devDependencies"]["electron"] == "41.1.1"
    assert package["scripts"]["start"] == "electron ."
    assert "--smoke-json" in package["scripts"]["smoke"]
    assert "--smoke-screenshot-file" in package["scripts"]["smoke:visual"]
    assert "electron-builder" not in json.dumps(package)


def test_electron_package_lock_pins_same_runtime() -> None:
    lock = json.loads(ELECTRON_LOCK.read_text(encoding="utf-8"))

    assert lock["packages"][""]["devDependencies"]["electron"] == "41.1.1"
    assert lock["packages"]["node_modules/electron"]["version"] == "41.1.1"


def test_desktop_wrapper_scripts_use_local_pinned_electron() -> None:
    start_body = START_SCRIPT.read_text(encoding="utf-8")
    visual_body = VISUAL_SCRIPT.read_text(encoding="utf-8")

    assert "node_modules\\.bin\\electron.cmd" in start_body
    assert "npm ci --prefix" in start_body
    assert "desktop\\electron" in start_body
    assert "node_modules\\.bin\\electron.cmd" in visual_body
    assert "visual_smoke_app_workspaces.py" in visual_body
    assert "electron-react-shell-1280x720.png" in visual_body


def test_build_script_reports_stable_internal_launcher_output() -> None:
    body = BUILD_SCRIPT.read_text(encoding="utf-8")

    assert "src\\coc_runner\\internal_local_launcher.py" in body
    assert "build-artifacts\\internal-launcher-exe" in body
    assert "CoCRunnerInternalLauncher" in body
    assert "PyInstaller" in body


def test_desktop_internal_shell_runbook_documents_boundaries() -> None:
    body = RUNBOOK.read_text(encoding="utf-8")

    assert "npm ci --prefix desktop/electron" in body
    assert ".\\scripts\\Start-ElectronShell.ps1" in body
    assert ".\\scripts\\Run-ElectronVisualSmoke.ps1 -Target app-workspaces" in body
    assert ".\\scripts\\Build-InternalLauncherExe.ps1" in body
    assert "not a complete React product migration" in body
    assert "Production HTTP provider agents remain disabled" in body
    assert "manual dry-run only" in body
    assert "no scheduler" in body
