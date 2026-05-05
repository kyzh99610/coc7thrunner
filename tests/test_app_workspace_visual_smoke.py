from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
VISUAL_SMOKE_SCRIPT = ROOT / "scripts" / "visual_smoke_app_workspaces.py"
WEB_APP_LAYOUT = ROOT / "src" / "coc_runner" / "api" / "web_app_layout.py"
PLAYTEST_LAYOUT = ROOT / "src" / "coc_runner" / "api" / "playtest_layout.py"


def _load_visual_smoke_module():
    spec = importlib.util.spec_from_file_location(
        "visual_smoke_app_workspaces",
        VISUAL_SMOKE_SCRIPT,
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_app_workspace_visual_smoke_helper_targets_human_workspaces() -> None:
    source = VISUAL_SMOKE_SCRIPT.read_text(encoding="utf-8")

    assert "app-keeper-workspace-1280x720.png" in source
    assert "app-investigator-workspace-1280x720.png" in source
    assert "playtest-keeper-workspace-1280x720.png" in source
    assert "/app/sessions/{session_id}/keeper" in source
    assert "/app/sessions/{session_id}/investigator/investigator-1" in source
    assert "--include-playtest" in source
    assert '"Keeper Workspace"' in source
    assert '"调查员工作区"' in source


def test_app_workspace_visual_smoke_helper_rejects_misleading_copy() -> None:
    module = _load_visual_smoke_module()

    module._assert_workspace_html(
        keeper_html="Keeper Workspace\nKeeper Operator Turn Snapshot\nPending review\nAI supervised draft",
        investigator_html="调查员工作区\n可见线索",
        include_playtest=False,
    )

    with pytest.raises(RuntimeError):
        module._assert_workspace_html(
            keeper_html="Keeper Workspace\nKeeper Operator Turn Snapshot\nPending review\nAI supervised draft\nLive Autonomous Beta",
            investigator_html="调查员工作区\n可见线索",
            include_playtest=False,
        )


def test_app_workspace_visual_smoke_helper_protects_investigator_boundary() -> None:
    module = _load_visual_smoke_module()

    keeper_html = "Keeper Workspace\nKeeper Operator Turn Snapshot\nPending review\nAI supervised draft"

    module._assert_workspace_html(
        keeper_html=keeper_html,
        investigator_html="调查员工作区\n可见线索\n最近可见事件",
        include_playtest=False,
    )

    with pytest.raises(RuntimeError):
        module._assert_workspace_html(
            keeper_html=keeper_html,
            investigator_html="调查员工作区\nkeeper_operator_turn_snapshot",
            include_playtest=False,
        )

    with pytest.raises(RuntimeError):
        module._assert_workspace_html(
            keeper_html=keeper_html,
            investigator_html="调查员工作区\nAI_PLAYER_SECRET_MARKER",
            include_playtest=False,
        )


def test_workspace_layouts_wrap_long_debug_keys_at_720p() -> None:
    app_styles = WEB_APP_LAYOUT.read_text(encoding="utf-8")
    playtest_styles = PLAYTEST_LAYOUT.read_text(encoding="utf-8")

    assert "overflow-wrap: anywhere" in app_styles
    assert ".content-grid > *" in app_styles
    assert ".surface-grid > *" in app_styles
    assert "overflow-wrap: anywhere" in playtest_styles
    assert ".summary-grid > *" in playtest_styles


def test_workspace_layouts_deemphasize_ai_and_debug_metadata() -> None:
    app_styles = WEB_APP_LAYOUT.read_text(encoding="utf-8")
    playtest_styles = PLAYTEST_LAYOUT.read_text(encoding="utf-8")

    assert ".review-gate-note" in app_styles
    assert ".debug-card" in app_styles
    assert ".ai-provenance > summary" in app_styles
    assert "诊断详情" in app_styles
    assert ".debug-card" in playtest_styles
    assert ".ai-provenance > summary" in playtest_styles
    assert "诊断详情" in playtest_styles
