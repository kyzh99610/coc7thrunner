from __future__ import annotations

import importlib.util
import struct
from pathlib import Path
from types import ModuleType


def _load_visual_smoke_module() -> ModuleType:
    script_path = Path("scripts/visual_smoke_sandbox_report.py")
    spec = importlib.util.spec_from_file_location("visual_smoke_sandbox_report", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _valid_html(*, extra: str = "") -> str:
    return f"""
<!doctype html>
<html lang="zh-CN">
<head>
  <title>雾港旅店的低语 · AI Sandbox Preview</title>
  <style>.turn-text {{ overflow-wrap: anywhere; }}</style>
</head>
<body>
  <h1>AI Sandbox Preview</h1>
  <section>Scenario: 雾港旅店的低语</section>
  <section>Scene: 旅店账房</section>
  <section>Stop reason: manual_review_required</section>
  <section>dry-run 拟议，等待人工审核，未写入权威状态。</section>
  <article>Keeper：建议 KP 核对旧账册和欠条。</article>
  <article>调查员 investigator-1：提出观察旅店账房的意图。</article>
  {extra}
</body>
</html>
"""


def _write_html(tmp_path: Path, html: str | None = None) -> Path:
    path = tmp_path / "sandbox-report.html"
    path.write_text(html if html is not None else _valid_html(), encoding="utf-8")
    return path


def test_visual_smoke_helper_finds_html_artifact_and_writes_json(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()
    html_path = _write_html(tmp_path)

    payload = module.run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert Path(payload["json_path"]).exists()
    assert payload["screenshot_captured"] is False


def test_visual_smoke_json_reports_source_level_success(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "out",
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert payload["requested_width"] == 1280
    assert payload["requested_height"] == 720
    assert payload["missing_required_text"] == []
    assert payload["forbidden_marker_hits"] == []
    assert payload["misleading_phrase_hits"] == []
    assert payload["wrapping_check"] is True


def test_visual_smoke_checks_required_text(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, "<html><body>AI Sandbox</body></html>"),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "雾港旅店的低语" in payload["missing_required_text"]
    assert "manual_review_required" in payload["missing_required_text"]


def test_visual_smoke_rejects_forbidden_raw_and_secret_markers(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()
    html_path = _write_html(
        tmp_path,
        _valid_html(extra="<p>raw_context secret_state_refs AI_PLAYER_SECRET_MARKER</p>"),
    )

    payload = module.run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "raw_context" in payload["forbidden_marker_hits"]
    assert "secret_state_refs" in payload["forbidden_marker_hits"]
    assert "AI_PLAYER_SECRET_MARKER" in payload["forbidden_marker_hits"]


def test_visual_smoke_rejects_misleading_autonomous_wording(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()
    html_path = _write_html(tmp_path, _valid_html(extra="<p>Live Autonomous autopilot</p>"))

    payload = module.run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "live autonomous" in payload["misleading_phrase_hits"]
    assert "autopilot" in payload["misleading_phrase_hits"]


def test_visual_smoke_records_dimensions_when_screenshot_is_skipped(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "out",
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert payload["screenshot_attempted"] is False
    assert payload["width"] == 0
    assert payload["height"] == 0
    assert payload["screenshot_error"] == "skipped"


def test_png_dimensions_helper_reads_png_header(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()
    path = tmp_path / "tiny.png"
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        b"\x00\x00\x00\rIHDR"
        + struct.pack(">II", 1280, 720)
        + b"\x08\x02\x00\x00\x00"
    )

    assert module._png_dimensions(path) == (1280, 720)


def test_visual_smoke_helper_does_not_require_db_dependency() -> None:
    source = Path("scripts/visual_smoke_sandbox_report.py").read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_visual_smoke_helper_does_not_call_model_shim_or_provider() -> None:
    source = Path("scripts/visual_smoke_sandbox_report.py").read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_visual_smoke_helper_does_not_import_api_or_table_loop() -> None:
    source = Path("scripts/visual_smoke_sandbox_report.py").read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "table_loop" not in source.lower()
    assert "uvicorn" not in source.lower()
