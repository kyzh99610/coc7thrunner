from __future__ import annotations

import re
from pathlib import Path

from scripts.visual_smoke_review_handoff_report import (
    scan_html_source,
    run_visual_smoke,
)


SAFE_HTML = """
<!doctype html>
<html>
<body>
<h1>AI Sandbox Review Handoff Preview</h1>
<p>review-ready artifact only</p>
<p>requires human review</p>
<p>not a DraftAction</p>
<p>not a ReviewedAction</p>
<p>not authoritative</p>
<p>creates_draft_action=false</p>
<p>creates_reviewed_action=false</p>
<p>creates_authoritative_action=false</p>
<p>review_enqueued=false</p>
<p>canonical_state_mutated=false</p>
<p>db_written=false</p>
<p>auto_approved=false</p>
<p>table_loop_used=false</p>
<p>behavior_memory_updated=false</p>
<p>candidate_count</p>
<p>handoff_fingerprint</p>
</body>
</html>
"""


def test_helper_passes_safe_html(tmp_path: Path) -> None:
    html_path = tmp_path / "review-handoff-report.html"
    html_path.write_text(SAFE_HTML, encoding="utf-8")

    payload = run_visual_smoke(
        html_path=html_path,
        output_dir=tmp_path,
        width=1280,
        height=720,
        skip_screenshot=True,
    )

    assert payload["success"] is True
    assert payload["source_success"] is True


def test_helper_checks_required_review_handoff_wording() -> None:
    result = scan_html_source("<html></html>")

    assert result["source_success"] is False
    assert "AI Sandbox Review Handoff Preview" in result["missing_required_text"]


def test_helper_rejects_raw_context() -> None:
    assert _rejected("raw_context")


def test_helper_rejects_raw_provider_envelope() -> None:
    assert _rejected("raw_provider_envelope")


def test_helper_rejects_raw_model_output() -> None:
    assert _rejected("raw_model_output")


def test_helper_rejects_session_json() -> None:
    assert _rejected("session_json")


def test_helper_rejects_private_notes() -> None:
    assert _rejected("private_notes")


def test_helper_rejects_secret_state_refs() -> None:
    assert _rejected("secret_state_refs")


def test_helper_rejects_ai_player_secret_marker() -> None:
    assert _rejected("AI_PLAYER_SECRET_MARKER")


def test_helper_rejects_authoritative_apply() -> None:
    assert _rejected("authoritative_apply")


def test_helper_rejects_enqueue_review() -> None:
    assert _rejected("enqueue_review")


def test_helper_rejects_approve_action() -> None:
    assert _rejected("approve_action")


def test_helper_rejects_table_loop() -> None:
    assert _rejected("table_loop")


def test_helper_rejects_canonical_progression() -> None:
    assert _rejected("canonical_progression")


def test_helper_rejects_positive_draft_action_wording() -> None:
    result = scan_html_source(SAFE_HTML + "\ncreated DraftAction")

    assert result["source_success"] is False
    assert "created DraftAction" in result["misleading_phrase_hits"]


def test_helper_rejects_positive_behavior_memory_update_wording() -> None:
    result = scan_html_source(SAFE_HTML + "\nbehavior memory updated")

    assert result["source_success"] is False
    assert "behavior memory updated" in result["misleading_phrase_hits"]


def test_helper_source_has_no_runtime_imports() -> None:
    source = Path("scripts/visual_smoke_review_handoff_report.py").read_text(
        encoding="utf-8"
    )
    import_lines = "\n".join(
        line
        for line in source.splitlines()
        if line.startswith("import ") or line.startswith("from ")
    ).casefold()
    import_tokens = set(re.split(r"[^a-z0-9_]+", import_lines))

    for forbidden in (
        "provider",
        "shim",
        "model",
        "api",
        "table_loop",
    ):
        assert forbidden not in import_tokens


def _rejected(marker: str) -> bool:
    result = scan_html_source(SAFE_HTML + f"\n{marker}")
    return result["source_success"] is False and marker in result["forbidden_marker_hits"]
