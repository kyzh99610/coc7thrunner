from __future__ import annotations

import importlib.util
import struct
from pathlib import Path
from types import ModuleType


def _load_visual_smoke_module() -> ModuleType:
    script_path = Path("scripts/visual_smoke_real_transport_mocked.py")
    spec = importlib.util.spec_from_file_location(
        "visual_smoke_real_transport_mocked",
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
  <title>AI Sandbox Live Shadow Loop Preview</title>
  <style>.line-text {{ overflow-wrap: anywhere; }}</style>
</head>
<body>
  <main>
    <h1>AI Sandbox Live Shadow Loop Preview</h1>
    <section>real transport / mocked HTTP transport / real_network_call=false</section>
    <section>copied DB / real localhost dry-run / one-round / not authoritative</section>
    <section>no DB write / no model call / no auto approve / no table-loop</section>
    <section>no process manager / no retry / requires human review</section>
    <section>canonical_state_mutated=false / raw provider body never persisted</section>
    <article>Keeper step: real-transport-shaped mocked proposal.</article>
    <article>Player step: real-transport-shaped mocked proposal.</article>
    {extra}
  </main>
</body>
</html>
"""


def _write_html(tmp_path: Path, html: str | None = None) -> Path:
    path = tmp_path / "live-shadow-loop-report.html"
    path.write_text(html if html is not None else _valid_html(), encoding="utf-8")
    return path


def test_helper_passes_on_safe_real_transport_mocked_html(tmp_path: Path) -> None:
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
    assert payload["real_network_call"] is False


def test_helper_checks_real_transport_mocked_http_and_no_network_wording(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            "<html><body>AI Sandbox Live Shadow Loop Preview</body></html>",
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "real transport" in payload["missing_required_text"]
    assert "mocked HTTP transport" in payload["missing_required_text"]
    assert "real_network_call=false" in payload["missing_required_text"]


def test_helper_checks_copied_db_real_localhost_and_one_round_wording(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.scan_html_source(
        "<style>.x{overflow-wrap: anywhere}</style>"
        "AI Sandbox Live Shadow Loop Preview real transport mocked HTTP transport "
        "real_network_call=false"
    )

    assert payload["source_success"] is False
    assert "copied DB" in payload["missing_required_text"]
    assert "real localhost dry-run" in payload["missing_required_text"]
    assert "one-round" in payload["missing_required_text"]


def test_helper_checks_authority_db_model_approve_and_table_boundaries(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.scan_html_source(
        "<style>.x{overflow-wrap: anywhere}</style>"
        "AI Sandbox Live Shadow Loop Preview real transport mocked HTTP transport "
        "real_network_call=false copied DB real localhost dry-run one-round"
    )

    assert payload["source_success"] is False
    assert "not authoritative" in payload["missing_required_text"]
    assert "no DB write" in payload["missing_required_text"]
    assert "no model call" in payload["missing_required_text"]
    assert "no auto approve" in payload["missing_required_text"]
    assert "no table-loop" in payload["missing_required_text"]


def test_helper_checks_no_process_manager_and_no_retry(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html().replace("no process manager / no retry / ", ""),
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "no process manager" in payload["missing_required_text"]
    assert "no retry" in payload["missing_required_text"]


def test_helper_rejects_raw_provider_body_when_not_allowed_phrase(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path, _valid_html(extra="<p>raw provider body leaked</p>")),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "raw provider body" in payload["forbidden_marker_hits"]


def test_helper_allows_raw_provider_body_never_persisted_phrase(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(tmp_path),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["forbidden_marker_hits"] == []


def test_helper_rejects_raw_model_provider_context_and_session_markers(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html(
                extra="<p>raw_model_output raw_provider_envelope raw_context raw session_json session_json</p>"
            ),
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "raw_model_output" in payload["forbidden_marker_hits"]
    assert "raw_provider_envelope" in payload["forbidden_marker_hits"]
    assert "raw_context" in payload["forbidden_marker_hits"]
    assert "raw session_json" in payload["forbidden_marker_hits"]
    assert "session_json" in payload["forbidden_marker_hits"]


def test_helper_rejects_secret_and_private_markers(tmp_path: Path) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html(extra="<p>secret_state_refs private_notes AI_PLAYER_SECRET_MARKER</p>"),
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "secret_state_refs" in payload["forbidden_marker_hits"]
    assert "private_notes" in payload["forbidden_marker_hits"]
    assert "AI_PLAYER_SECRET_MARKER" in payload["forbidden_marker_hits"]


def test_helper_rejects_direct_mutate_approve_and_table_loop_markers(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html(
                extra="<p>execute_directly mutate_state authoritative_apply enqueue_review approve_action table_loop</p>"
            ),
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "execute_directly" in payload["forbidden_marker_hits"]
    assert "mutate_state" in payload["forbidden_marker_hits"]
    assert "authoritative_apply" in payload["forbidden_marker_hits"]
    assert "enqueue_review" in payload["forbidden_marker_hits"]
    assert "approve_action" in payload["forbidden_marker_hits"]
    assert "table_loop" in payload["forbidden_marker_hits"]


def test_helper_rejects_misleading_production_or_autonomous_wording(
    tmp_path: Path,
) -> None:
    module = _load_visual_smoke_module()

    payload = module.run_visual_smoke(
        html_path=_write_html(
            tmp_path,
            _valid_html(extra="<p>production AI enabled autonomous campaign live autonomous autopilot</p>"),
        ),
        output_dir=tmp_path / "out",
        skip_screenshot=True,
    )

    assert payload["success"] is False
    assert "production AI enabled" in payload["misleading_phrase_hits"]
    assert "autonomous campaign" in payload["misleading_phrase_hits"]
    assert "live autonomous" in payload["misleading_phrase_hits"]
    assert "autopilot" in payload["misleading_phrase_hits"]


def test_helper_does_not_require_db_dependency() -> None:
    source = Path("scripts/visual_smoke_real_transport_mocked.py").read_text(
        encoding="utf-8"
    )

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_helper_does_not_call_model_shim_or_provider_runtime() -> None:
    source = Path("scripts/visual_smoke_real_transport_mocked.py").read_text(
        encoding="utf-8"
    )

    assert "local_provider_generate_shim" not in source
    assert "local_provider_smoke" not in source
    assert "ai_provider_envelope" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_helper_has_no_production_api_or_table_loop_imports() -> None:
    source = Path("scripts/visual_smoke_real_transport_mocked.py").read_text(
        encoding="utf-8"
    )

    assert "fastapi" not in source.lower()
    assert "table_loop_service" not in source.lower()
    assert "uvicorn" not in source.lower()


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
