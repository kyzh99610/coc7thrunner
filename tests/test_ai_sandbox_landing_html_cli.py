from __future__ import annotations

import io
import json
from pathlib import Path

from coc_runner.cli import ai_sandbox_landing_html
from coc_runner.cli.ai_sandbox_landing_html import run_ai_sandbox_landing_html


def _touch(path: Path, text: str = "artifact") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _run(
    tmp_path: Path,
    *,
    include_artifacts: bool,
    title: str = "AI Sandbox Landing · Internal Preview",
    extra: list[str] | None = None,
):
    output_path = tmp_path / "landing.html"
    argv = [
        "--output",
        str(output_path),
        "--title",
        title,
    ]
    if include_artifacts:
        argv.extend(
            [
                "--selection-html",
                str(_touch(tmp_path / "selection" / "selection-preview.html")),
                "--selection-smoke",
                str(_touch(tmp_path / "selection-visual" / "selection-smoke.md")),
                "--battle-report-html",
                str(_touch(tmp_path / "live-html" / "live-sandbox-report.html")),
                "--battle-report-smoke",
                str(_touch(tmp_path / "live-visual" / "battle-smoke.md")),
                "--runbook",
                str(_touch(tmp_path / "docs" / "runbook.md")),
            ]
        )
    if extra:
        argv.extend(extra)
    stdout = io.StringIO()
    stderr = io.StringIO()
    exit_code = run_ai_sandbox_landing_html(
        argv,
        stdout=stdout,
        stderr=stderr,
    )
    return exit_code, output_path, stdout.getvalue(), stderr.getvalue()


def test_cli_renders_landing_html_with_all_artifacts_present(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path, include_artifacts=True)

    assert exit_code == 0
    assert stderr == ""
    summary = json.loads(stdout)
    assert summary["ok"] is True
    assert summary["available_count"] == 5
    assert summary["missing_count"] == 0
    assert "<!doctype html>" in output_path.read_text(encoding="utf-8")


def test_cli_renders_graceful_missing_state_when_artifacts_absent(tmp_path: Path) -> None:
    exit_code, output_path, stdout, stderr = _run(tmp_path, include_artifacts=False)

    assert exit_code == 0
    assert stderr == ""
    summary = json.loads(stdout)
    html = output_path.read_text(encoding="utf-8")
    assert summary["available_count"] == 0
    assert summary["missing_count"] == 5
    assert "not generated yet" in html
    assert "not configured yet" in html


def test_html_contains_safety_boundary_copy(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8")
    assert "Internal developer mode" in html
    assert "内部开发者预览" in html
    assert "Not production UI" in html
    assert "不是 production UI" in html
    assert "No auto approve" in html
    assert "不会 auto approve" in html
    assert "No authoritative mutation" in html
    assert "未写入权威状态" in html


def test_html_contains_artifact_only_actors_not_canonical(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8")
    assert "Artifact-only actors not canonical" in html
    assert "artifact-only actors, not canonical actors" in html


def test_html_contains_flow_sections(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8")
    assert "Selection Preview" in html
    assert "Selection HTML" in html
    assert "Live Preview / Battle Report" in html
    assert "Battle Report HTML" in html
    assert "Runbook" in html


def test_html_contains_disabled_future_cards(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8")
    assert "Multi-round Shadow Preview" in html
    assert "Review-gated Progression" in html
    assert "Production Auto-run" in html
    assert "future / disabled" in html


def test_html_escapes_malicious_title_and_path_text(tmp_path: Path) -> None:
    malicious_path = r"missing<script>alert(1)</script>.html"
    _, output_path, _, _ = _run(
        tmp_path,
        include_artifacts=False,
        title="<script>title()</script>",
        extra=["--selection-html", malicious_path],
    )

    html = output_path.read_text(encoding="utf-8")
    assert "<script>title()</script>" not in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;title()&lt;/script&gt;" in html
    assert "missing&lt;script&gt;alert(1)&lt;/script&gt;.html" in html


def test_html_does_not_contain_raw_secret_or_direct_mutation_markers(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8")
    forbidden = [
        "raw_context",
        "raw_model_output",
        "raw_provider_envelope",
        "secret_state_refs",
        "private_notes",
        "AI_PLAYER_SECRET_MARKER",
        "execute_directly",
        "mutate_state",
        "authoritative_apply",
    ]
    for marker in forbidden:
        assert marker not in html


def test_html_does_not_imply_enabled_production_or_autonomous_run(tmp_path: Path) -> None:
    _, output_path, _, _ = _run(tmp_path, include_artifacts=True)

    html = output_path.read_text(encoding="utf-8").lower()
    assert "production ai enabled" not in html
    assert "autonomous campaign" not in html
    assert "live autonomous" not in html
    assert "autopilot" not in html
    assert "auto approve enabled" not in html


def test_cli_has_no_db_or_session_service_dependency() -> None:
    source = Path(ai_sandbox_landing_html.__file__).read_text(encoding="utf-8")

    assert "SessionService" not in source
    assert "sqlite" not in source.lower()
    assert "repository" not in source.lower()


def test_cli_has_no_provider_shim_or_model_dependency() -> None:
    source = Path(ai_sandbox_landing_html.__file__).read_text(encoding="utf-8")

    assert "local_provider_generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "ProviderModelAgent" not in source
    assert "llama" not in source.lower()
    assert "ollama" not in source.lower()


def test_cli_has_no_api_or_table_loop_import() -> None:
    source = Path(ai_sandbox_landing_html.__file__).read_text(encoding="utf-8")

    assert "fastapi" not in source.lower()
    assert "routes" not in source.lower()
    assert "table_loop" not in source.lower()
