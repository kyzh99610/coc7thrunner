from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType


def _load_visual_smoke_module() -> ModuleType:
    script_path = Path("scripts/visual_smoke_provider_real_mode_fake_server_report.py")
    spec = importlib.util.spec_from_file_location(
        "visual_smoke_provider_real_mode_fake_server_report",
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
  <title>AI Sandbox Provider-Backed One-Round Preview</title>
</head>
<body>
  <main>
    <h1>AI Sandbox Provider-Backed One-Round Preview</h1>
    <section>real-provider mode / actual HTTP transport / test HTTP server</section>
    <section>not real provider success / 1 AI KP + 2 AI PL / one round</section>
    <section>actor call order / provider_called_count</section>
    <section>raw_provider_body_persisted=false</section>
    <section>canonical_state_mutated=false / requires human review</section>
    <section>no DB write / no process manager / no retry</section>
    <section>no auto approve / no table-loop</section>
    {extra}
  </main>
</body>
</html>
"""


def _write_html(tmp_path: Path, html: str | None = None) -> Path:
    path = tmp_path / "provider-real-mode-fake-server-report.html"
    path.write_text(html if html is not None else _valid_html(), encoding="utf-8")
    return path


def test_helper_passes_safe_real_mode_fake_server_html(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True
    assert Path(payload["json_path"]).exists()
    assert Path(payload["report_path"]).exists()


def test_helper_checks_required_real_mode_wording(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            "<html><body>AI Sandbox Provider-Backed One-Round Preview</body></html>",
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "real-provider mode" in payload["missing_required_text"]
    assert "actual HTTP transport" in payload["missing_required_text"]
    assert "test HTTP server" in payload["missing_required_text"]
    assert "not real provider success" in payload["missing_required_text"]


def test_helper_allows_not_real_provider_success_boundary(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["forbidden_marker_hits"] == []
    assert payload["misleading_phrase_hits"] == []


def test_helper_rejects_raw_context(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>raw_context</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "raw_context" in payload["forbidden_marker_hits"]


def test_helper_rejects_raw_provider_envelope(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>raw_provider_envelope</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "raw_provider_envelope" in payload["forbidden_marker_hits"]


def test_helper_rejects_raw_model_output(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>raw_model_output</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "raw_model_output" in payload["forbidden_marker_hits"]


def test_helper_rejects_private_notes(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>private_notes</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "private_notes" in payload["forbidden_marker_hits"]


def test_helper_rejects_ai_player_secret_marker(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>AI_PLAYER_SECRET_MARKER</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "AI_PLAYER_SECRET_MARKER" in payload["forbidden_marker_hits"]


def test_helper_rejects_table_loop(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>table_loop</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "table_loop" in payload["forbidden_marker_hits"]


def test_helper_rejects_production_ai_enabled(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>production AI enabled</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "production AI enabled" in payload["misleading_phrase_hits"]


def test_helper_rejects_canonical_progression(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>canonical progression</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "canonical progression" in payload["misleading_phrase_hits"]


def test_helper_rejects_real_provider_success_without_not_boundary(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>real provider success</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert "real provider success" in payload["forbidden_marker_hits"]
    assert "real provider success" in payload["misleading_phrase_hits"]


def test_helper_source_has_no_runtime_or_authoritative_imports() -> None:
    source = Path("scripts/visual_smoke_provider_real_mode_fake_server_report.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )

    forbidden_import_fragments = (
        "SessionService",
        "repository",
        "review_service",
        "approve",
        "table_loop",
        "api.",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
        "process_manager",
        "shim",
        "provider_runtime",
        "local_provider",
    )
    lowered = import_lines.casefold()
    for marker in forbidden_import_fragments:
        assert marker.casefold() not in lowered
