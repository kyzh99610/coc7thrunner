from __future__ import annotations

import importlib.util
import struct
from pathlib import Path
from types import ModuleType


def _load_visual_smoke_module() -> ModuleType:
    script_path = Path("scripts/visual_smoke_ai_sandbox_landing.py")
    spec = importlib.util.spec_from_file_location(
        "visual_smoke_ai_sandbox_landing",
        script_path,
    )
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
  <title>AI Sandbox Landing · Internal Preview</title>
  <style>.path {{ overflow-wrap: anywhere; }}</style>
</head>
<body>
  <main>
    <h1>AI Sandbox Landing · Internal Preview</h1>
    <section>Internal developer mode / internal developer mode</section>
    <section>Not production UI / not production UI</section>
    <section>Production agent=local disabled / production agent=local disabled</section>
    <section>No auto approve / no auto approve</section>
    <section>No authoritative mutation / no authoritative mutation</section>
    <section>Artifact-only actors not canonical / artifact-only actors not canonical</section>
    <section><h2>Selection Preview</h2><p>Selection Visual Smoke</p></section>
    <section><h2>Live Preview / Battle Report</h2><p>Battle Report Visual Smoke</p></section>
    <section><h2>Runbook</h2><p>Internal command chain</p></section>
    <section><h2>Multi-round Shadow Preview</h2><p>future / disabled</p></section>
    <section><h2>Review-gated Progression</h2><p>future / disabled</p></section>
    <section><h2>Production Auto-run</h2><p>absent / forbidden now</p></section>
    {extra}
  </main>
</body>
</html>
"""


def _write_html(tmp_path: Path, html: str | None = None) -> Path:
    path = tmp_path / "ai-sandbox-landing.html"
    path.write_text(html if html is not None else _valid_html(), encoding="utf-8")
    return path


def test_visual_smoke_helper_inspects_landing_html_artifact(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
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


def test_visual_smoke_checks_required_landing_text(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, "<html><body>AI Sandbox Landing</body></html>"),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "Internal Preview" in payload["missing_required_text"]
    assert "Selection Visual Smoke" in payload["missing_required_text"]
    assert "Review-gated Progression" in payload["missing_required_text"]


def test_visual_smoke_rejects_raw_secret_and_provider_markers(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()
    html_path = _write_html(
        tmp_path,
        _valid_html(extra="<p>raw_context raw_provider_envelope private_notes</p>"),
    )

    payload = module.run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "raw_context" in payload["forbidden_marker_hits"]
    assert "raw_provider_envelope" in payload["forbidden_marker_hits"]
    assert "private_notes" in payload["forbidden_marker_hits"]


def test_visual_smoke_rejects_misleading_production_or_autonomous_wording(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()
    html_path = _write_html(
        tmp_path,
        _valid_html(extra="<p>production AI enabled live autonomous autopilot</p>"),
    )

    payload = module.run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "production AI enabled" in payload["misleading_phrase_hits"]
    assert "live autonomous" in payload["misleading_phrase_hits"]
    assert "autopilot" in payload["misleading_phrase_hits"]


def test_visual_smoke_allows_no_auto_approve_but_rejects_enabled_copy(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    allowed = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "allowed",
        skip_screenshot=True,
    )
    rejected = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html(extra="<p>auto approve enabled</p>"),
        ),
        output_dir=tmp_path / "rejected",
        skip_screenshot=True,
    )

    assert allowed["success"] is True
    assert "auto approve enabled" not in allowed["misleading_phrase_hits"]
    assert rejected["success"] is False
    assert "auto approve enabled" in rejected["misleading_phrase_hits"]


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
    source = Path("scripts/visual_smoke_ai_sandbox_landing.py").read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_visual_smoke_helper_does_not_call_model_shim_or_provider() -> None:
    source = Path("scripts/visual_smoke_ai_sandbox_landing.py").read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_visual_smoke_helper_does_not_import_api_or_table_loop() -> None:
    source = Path("scripts/visual_smoke_ai_sandbox_landing.py").read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "table_loop" not in source.lower()
    assert "uvicorn" not in source.lower()
