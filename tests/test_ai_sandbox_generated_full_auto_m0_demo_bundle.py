from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import pytest

from scripts.build_generated_full_auto_m0_demo_bundle import (
    _scan_forbidden_text,
    run,
)
from scripts.visual_smoke_generated_full_auto_replay_viewer import (
    strip_explicit_negative_safety_fields,
)


FLAGS = (
    "--mock-provider",
    "--sandbox-only-ack",
    "--artifact-only-ack",
    "--generated-scenario-ack",
    "--generated-party-ack",
    "--non-authoritative-ack",
    "--no-db-write",
    "--no-real-provider",
    "--no-review-enqueue",
    "--no-canonical-mutation",
    "--no-table-loop",
    "--skip-screenshot",
)

EXPECTED_ARTIFACTS = (
    "generated-provider-full-auto-run.json",
    "generated-provider-full-auto-preview.md",
    "generated-provider-full-auto-run-summary.md",
    "generated-provider-full-auto-report.html",
    "generated-provider-full-auto-report-1280x720.json",
    "generated-provider-full-auto-report-visual-smoke.md",
    "generated-full-auto-replay-viewer.html",
    "generated-full-auto-replay-viewer.md",
    "generated-full-auto-replay-viewer-smoke.json",
    "generated-full-auto-replay-viewer-smoke.md",
    "generated-full-auto-m0-demo-index.html",
    "generated-full-auto-m0-demo-index.md",
    "generated-full-auto-m0-demo-manifest.json",
)


class DemoBundleResult:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.output_dir = Path(payload["manifest_path"]).parent
        self.manifest_path = Path(payload["manifest_path"])
        self.index_html_path = Path(payload["index_html_path"])
        self.index_md_path = Path(payload["index_md_path"])
        self.manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        self.index_html = self.index_html_path.read_text(encoding="utf-8")
        self.index_md = self.index_md_path.read_text(encoding="utf-8")
        self.artifact_text = "\n".join(
            (self.output_dir / name).read_text(encoding="utf-8")
            for name in EXPECTED_ARTIFACTS
            if (self.output_dir / name).exists()
        )


def test_demo_bundle_helper_generates_all_expected_artifacts(tmp_path: Path) -> None:
    result = _build_bundle(tmp_path)

    for name in EXPECTED_ARTIFACTS:
        assert (result.output_dir / name).exists()


def test_manifest_json_exists(tmp_path: Path) -> None:
    assert _build_bundle(tmp_path).manifest_path.exists()


def test_index_html_exists(tmp_path: Path) -> None:
    assert _build_bundle(tmp_path).index_html_path.exists()


def test_index_markdown_exists(tmp_path: Path) -> None:
    assert _build_bundle(tmp_path).index_md_path.exists()


@pytest.mark.parametrize(
    ("field", "expected"),
    (
        ("generated_scenario", True),
        ("generated_party", True),
        ("run_completed", True),
        ("mock_provider", True),
        ("real_provider_touched", False),
        ("raw_provider_body_persisted", False),
        ("db_written", False),
        ("review_enqueued", False),
        ("canonical_state_mutated", False),
        ("table_loop_used", False),
        ("behavior_memory_updated", False),
        ("replay_viewer_generated", True),
        ("replay_viewer_visual_smoke_success", True),
        ("rule_cues_present", True),
        ("clue_progression_present", True),
    ),
)
def test_manifest_marks_boundary_fields(
    tmp_path: Path,
    field: str,
    expected: object,
) -> None:
    result = _build_bundle(tmp_path)

    assert result.manifest[field] == expected


@pytest.mark.parametrize(
    "field",
    ("run_fingerprint", "generation_fingerprint", "integrated_fingerprint"),
)
def test_manifest_includes_fingerprints(tmp_path: Path, field: str) -> None:
    value = _build_bundle(tmp_path).manifest[field]

    assert isinstance(value, str)
    assert value


def test_manifest_includes_visual_smoke_success(tmp_path: Path) -> None:
    assert _build_bundle(tmp_path).manifest["visual_smoke_success"] is True


def test_manifest_includes_cyber_cricket_telemetry_summary(tmp_path: Path) -> None:
    telemetry = _build_bundle(tmp_path).manifest["cyber_cricket_telemetry"]

    assert telemetry["viewer_readiness_score"] == 100
    assert telemetry["run_quality_label"] == "demo-ready"
    assert telemetry["clue_progression_present"] is True
    assert telemetry["replay_viewer_generated"] is True


def test_manifest_artifact_entries_have_size_bytes(tmp_path: Path) -> None:
    entries = _build_bundle(tmp_path).manifest["artifact_entries"]

    assert entries
    assert all(entry["size_bytes"] > 0 for entry in entries)


def test_manifest_artifact_entries_have_fingerprints(tmp_path: Path) -> None:
    entries = _build_bundle(tmp_path).manifest["artifact_entries"]

    assert entries
    assert all(re.fullmatch(r"[0-9a-f]{64}", entry["fingerprint"]) for entry in entries)


@pytest.mark.parametrize(
    "kind",
    (
        "REPLAY_VIEWER_HTML",
        "REPLAY_VIEWER_MD",
        "REPLAY_VIEWER_VISUAL_SMOKE_JSON",
        "REPLAY_VIEWER_VISUAL_SMOKE_MD",
    ),
)
def test_manifest_includes_replay_viewer_artifact_entries(
    tmp_path: Path,
    kind: str,
) -> None:
    entries = _build_bundle(tmp_path).manifest["artifact_entries"]

    assert any(entry["kind"] == kind for entry in entries)


@pytest.mark.parametrize(
    "required_text",
    (
        "Generated Full-Auto AI Sandbox M0 Demo",
        "Cyber-cricket preview",
        "Generated scenario",
        "Generated party",
        "AI KP + AI PL",
        "Round-by-round timeline",
        "Observer summary",
        "Open HTML report",
        "Run JSON",
        "Preview Markdown",
        "Run summary",
        "Visual smoke report",
        "Replay / Observer Viewer",
        "Open replay viewer",
        "Replay viewer HTML",
        "Replay viewer Markdown",
        "Replay viewer visual smoke",
        "CoC rule cue summary",
        "Clue progression",
        "Cyber-cricket telemetry",
        "塞博斗蛐蛐可看性指标",
        "viewer_readiness_score",
        "run_quality_label",
        "Manifest",
        "Sandbox only",
        "Mock provider only",
        "Not authoritative",
        "No DB write",
        "No real provider",
        "No review enqueue",
        "No canonical mutation",
        "No table-loop",
        "Requires human review for handoff",
    ),
)
def test_index_html_contains_required_text(tmp_path: Path, required_text: str) -> None:
    assert required_text in _build_bundle(tmp_path).index_html


def test_index_html_has_no_script_tag(tmp_path: Path) -> None:
    assert "<script" not in _build_bundle(tmp_path).index_html.casefold()


def test_index_html_has_no_external_js(tmp_path: Path) -> None:
    html = _build_bundle(tmp_path).index_html.casefold()

    assert 'src="http' not in html
    assert "src='http" not in html


def test_index_html_has_no_remote_image_reference(tmp_path: Path) -> None:
    html = _build_bundle(tmp_path).index_html.casefold()

    assert "<img" not in html
    assert 'src="http' not in html


@pytest.mark.parametrize(
    "required_text",
    (
        "Replay / Observer Viewer",
        "Open replay viewer",
        "CoC rule cue summary",
        "Clue progression",
        "Cyber-cricket telemetry",
        "viewer_readiness_score",
    ),
)
def test_index_markdown_contains_replay_viewer_section(
    tmp_path: Path,
    required_text: str,
) -> None:
    assert required_text in _build_bundle(tmp_path).index_md


@pytest.mark.parametrize(
    ("players", "expected"),
    ((1, "--players"), (5, "--players")),
)
def test_rejects_players_outside_range(
    tmp_path: Path,
    players: int,
    expected: str,
) -> None:
    result = _run_bundle(tmp_path, players=players)

    assert result["code"] == 2
    assert expected in result["stderr"]


def test_rejects_max_rounds_zero(tmp_path: Path) -> None:
    result = _run_bundle(tmp_path, max_rounds=0)

    assert result["code"] == 2
    assert "--max-rounds" in result["stderr"]


@pytest.mark.parametrize(
    "flag",
    (
        "--mock-provider",
        "--generated-scenario-ack",
        "--generated-party-ack",
        "--no-real-provider",
        "--no-canonical-mutation",
    ),
)
def test_rejects_missing_required_flag(tmp_path: Path, flag: str) -> None:
    result = _run_bundle(tmp_path, omit=(flag,))

    assert result["code"] == 2
    assert flag in result["stderr"]


def test_rejects_output_traversal(tmp_path: Path) -> None:
    result = _run_bundle(tmp_path, output_dir=Path("..") / "unsafe")

    assert result["code"] == 2
    assert "traversal" in result["stderr"]


def test_rejects_data_coc_runner_db_output(tmp_path: Path) -> None:
    result = _run_bundle(tmp_path, output_dir=tmp_path / "data" / "coc_runner.db")

    assert result["code"] == 2
    assert "Production DB path" in result["stderr"]


@pytest.mark.parametrize(
    "explicit_negative",
    (
        '"behavior_memory_updated": false',
        "behavior_memory_updated=false",
        "behavior memory updated: false",
        "behavior memory updated=false",
        "behavior memory updated: no",
        "<dt>behavior memory updated</dt><dd>false</dd>",
    ),
)
def test_bundle_scanner_allows_explicit_negative_behavior_memory_fields(
    explicit_negative: str,
) -> None:
    assert _scan_forbidden_text(explicit_negative) is None


@pytest.mark.parametrize(
    "misleading_text",
    (
        "behavior memory updated",
        "behavior memory updated=true",
        "behavior memory updated: true",
        "behavior memory updated successfully",
        "behavior memory updated=false but later updated successfully",
        "some_other_field=false; behavior memory updated",
        "false - behavior memory updated",
    ),
)
def test_bundle_scanner_rejects_ambiguous_or_positive_behavior_memory_claims(
    misleading_text: str,
) -> None:
    assert _scan_forbidden_text(misleading_text) == (
        "misleading phrase found: behavior memory updated"
    )


@pytest.mark.parametrize(
    "marker",
    (
        "raw_context",
        "raw_provider_envelope",
        "raw_model_output",
        "session_json",
        "private_notes",
        "secret_state_refs",
        "enqueue_review",
        "approve_action",
        "table_loop",
        "production_ai_enabled",
        "autonomous_canonical",
        "canonical_progression",
        "real provider started",
        "review was enqueued",
        "canonical state updated",
        "behavior memory updated",
    ),
)
def test_forbidden_markers_absent_from_bundle_text_artifacts(
    tmp_path: Path,
    marker: str,
) -> None:
    result = _build_bundle(tmp_path)

    assert marker not in _artifact_text_without_allowed_boundaries(result)


def test_source_has_no_real_provider_or_model_process_startup_code() -> None:
    source = Path("scripts/build_generated_full_auto_m0_demo_bundle.py").read_text(
        encoding="utf-8"
    )

    assert "subprocess" not in source.casefold()
    assert "start-process" not in source.casefold()
    assert "ollama" not in source.casefold()
    assert "llama" not in source.casefold()


def test_source_has_no_db_service_review_approve_or_table_loop_imports() -> None:
    source = Path("scripts/build_generated_full_auto_m0_demo_bundle.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line for line in source.splitlines() if line.startswith(("import ", "from "))
    )
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines.casefold()))

    for forbidden in (
        "provider_runtime",
        "shim",
        "model_process",
        "api",
        "table_loop",
        "db",
        "database",
        "review_service",
        "approve",
        "fastapi",
        "sqlite",
        "sqlalchemy",
        "llama",
        "ollama",
    ):
        assert forbidden not in import_tokens


def _build_bundle(tmp_path: Path) -> DemoBundleResult:
    result = _run_bundle(tmp_path)
    assert result["code"] == 0, result["stderr"]
    return DemoBundleResult(json.loads(result["stdout"]))


def _run_bundle(
    tmp_path: Path,
    *,
    output_dir: Path | None = None,
    players: int = 3,
    max_rounds: int = 3,
    omit: tuple[str, ...] = (),
) -> dict[str, Any]:
    target = output_dir or tmp_path / "phase26a"
    args = [
        "--output-dir",
        str(target),
        "--players",
        str(players),
        "--max-rounds",
        str(max_rounds),
        *FLAGS,
    ]
    filtered_args = [arg for arg in args if arg not in set(omit)]
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = run(filtered_args, stdout=stdout, stderr=stderr)
    return {
        "code": code,
        "stdout": stdout.getvalue(),
        "stderr": stderr.getvalue(),
    }


def _artifact_text_without_allowed_boundaries(result: DemoBundleResult) -> str:
    replacements = {
        "table_loop_used": "table-loop-boundary-field",
        "No table-loop": "table-loop-not-run",
        "review_enqueued": "review-boundary-field",
        "No review enqueue": "review-not-enqueued",
        "canonical_state_mutated": "canonical-boundary-field",
        "No canonical mutation": "canonical-not-mutated",
        "behavior_memory_updated": "behavior-memory-boundary-field",
        "No behavior memory update": "behavior-memory-not-updated",
        "raw_provider_body_persisted": "raw-provider-body-boundary-field",
        "Mock provider only": "mock-provider-only-boundary",
        "No real provider": "real-provider-not-used",
        "real_provider_touched": "real-provider-boundary-field",
        "KP-only truth fingerprint only": "kp-truth-fingerprint-only",
        "player-private profiles": "player-private-profiles-boundary",
    }
    sanitized = strip_explicit_negative_safety_fields(result.artifact_text)
    for source, replacement in replacements.items():
        sanitized = sanitized.replace(source, replacement)
    return sanitized
