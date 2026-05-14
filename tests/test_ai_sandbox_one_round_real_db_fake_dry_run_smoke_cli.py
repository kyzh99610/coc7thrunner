from __future__ import annotations

import json
import sqlite3
from io import StringIO
from pathlib import Path

from coc_runner.cli import ai_sandbox_one_round_real_db_fake_dry_run_smoke
from coc_runner.cli.ai_sandbox_one_round_real_db_fake_dry_run_smoke import (
    run_ai_sandbox_one_round_real_db_fake_dry_run_smoke,
)


SESSION_ID = "session-phase16n"
BASE_STATE_VERSION = 7


def test_cli_writes_all_five_artifacts_using_tmp_sqlite_fixture(tmp_path: Path) -> None:
    code, stdout, stderr, output_dir = _run(tmp_path)

    assert code == 0, stderr
    assert json.loads(stdout)["success"] is True
    assert (output_dir / "live-shadow-loop-read-model.json").exists()
    assert (output_dir / "live-shadow-loop-preview.md").exists()
    assert (output_dir / "live-shadow-loop-report.html").exists()
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    assert (output_dir / "live-shadow-loop-smoke-placeholder.json").exists()


def test_stdout_contains_real_db_probe_and_fake_dry_run(tmp_path: Path) -> None:
    code, stdout, _, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["real_db_probe"] is True
    assert payload["fake_dry_run"] is True


def test_stdout_contains_stop_reason_and_artifact_paths(tmp_path: Path) -> None:
    code, stdout, _, _ = _run(tmp_path)
    payload = json.loads(stdout)

    assert code == 0
    assert payload["stop_reason"] == "max_rounds_reached"
    assert payload["outputs"]["read_model_json"].endswith("live-shadow-loop-read-model.json")
    assert payload["outputs"]["report_html"].endswith("live-shadow-loop-report.html")


def test_json_contains_canonical_boundaries(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    payload = _read_model(output_dir)

    assert payload["canonical_state_mutated"] is False
    assert payload["not_authoritative"] is True
    assert payload["requires_human_review"] is True
    assert payload["db_unchanged"] is True


def test_markdown_contains_real_db_probe_fake_dry_run_and_one_round(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    markdown = (output_dir / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "real DB probe" in markdown
    assert "fake dry-run" in markdown
    assert "one-round" in markdown


def test_markdown_contains_safety_boundaries(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    markdown = (output_dir / "live-shadow-loop-preview.md").read_text(encoding="utf-8")

    assert "no DB write" in markdown
    assert "no model call" in markdown
    assert "no auto approve" in markdown
    assert "no table-loop" in markdown


def test_html_contains_live_shadow_loop_preview_heading(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    html = (output_dir / "live-shadow-loop-report.html").read_text(encoding="utf-8")

    assert "AI Sandbox Live Shadow Loop Preview" in html


def test_missing_db_url_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, db_url=None)

    assert code == 2
    assert "missing_db_url" in stderr


def test_missing_session_id_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, session_id=None)

    assert code == 2
    assert "missing_session_id" in stderr


def test_missing_use_real_db_probe_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, use_real_db_probe=False)

    assert code == 2
    assert "use_real_db_probe_required" in stderr


def test_missing_fake_visible_summary_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, fake_visible_summary=False)

    assert code == 2
    assert "fake_visible_summary_required" in stderr


def test_missing_fake_dry_run_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, fake_dry_run=False)

    assert code == 2
    assert "fake_dry_run_required" in stderr


def test_missing_shadow_preview_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, shadow_preview_ack=False)

    assert code == 2
    assert "shadow_preview_ack_required" in stderr


def test_missing_drift_warning_ack_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, drift_warning_ack=False)

    assert code == 2
    assert "drift_warning_ack_required" in stderr


def test_missing_dry_run_only_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, dry_run_only=False)

    assert code == 2
    assert "dry_run_only_required" in stderr


def test_missing_no_auto_approve_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_auto_approve=False)

    assert code == 2
    assert "no_auto_approve_required" in stderr


def test_missing_no_table_loop_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_table_loop=False)

    assert code == 2
    assert "no_table_loop_required" in stderr


def test_missing_no_review_enqueue_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, no_review_enqueue=False)

    assert code == 2
    assert "no_review_enqueue_required" in stderr


def test_same_keeper_player_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, player_actor="keeper")

    assert code == 2
    assert "duplicate_actor_id" in stderr


def test_base_url_provider_flag_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, extra_args=["--base-url", "http://127.0.0.1:11500/generate"])

    assert code == 2
    assert "real_provider_flag_rejected" in stderr


def test_max_rounds_other_than_one_rejected(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(tmp_path, max_rounds="2")

    assert code == 2
    assert "invalid_max_rounds" in stderr


def test_missing_session_in_tmp_db_writes_safe_result(tmp_path: Path) -> None:
    code, stdout, _, output_dir = _run(tmp_path, session_id="missing-session")
    payload = json.loads(stdout)

    assert code == 2
    assert payload["stop_reason"] == "session_missing"
    assert payload["success"] is False
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()
    assert _read_model(output_dir)["collected_proposals"] == []


def test_missing_sessions_table_safe_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "missing-table.db"
    with sqlite3.connect(db_path):
        pass

    code, stdout, _, output_dir = _run(
        tmp_path,
        db_url=_db_url(db_path),
        create_db=False,
    )

    assert code == 2
    assert json.loads(stdout)["stop_reason"] == "db_probe_query_failed"
    assert (output_dir / "live-shadow-loop-run-summary.md").exists()


def test_malformed_payload_safe_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "malformed.db"
    _write_session_db(db_path, session_json='{"private_notes": "do not leak"')

    code, stdout, _, output_dir = _run(
        tmp_path,
        db_url=_db_url(db_path),
        create_db=False,
    )

    assert code == 2
    assert json.loads(stdout)["stop_reason"] == "db_probe_json_invalid"
    assert "private_notes" not in _artifact_text(output_dir)


def test_db_post_mutation_detected_via_test_hook(tmp_path: Path) -> None:
    code, stdout, _, output_dir = _run(tmp_path, simulate_db_post_mutation=True)
    payload = json.loads(stdout)
    read_model = _read_model(output_dir)

    assert code == 2
    assert payload["stop_reason"] == "db_mutation_detected"
    assert read_model["stop_reason"] == "db_mutation_detected"
    assert read_model["db_unchanged"] is False


def test_artifacts_contain_no_raw_payload_markers(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = _artifact_text(output_dir).casefold()

    assert "session_json" not in text
    assert "draft_actions" not in text
    assert "reviewed_actions" not in text
    assert "authoritative_actions" not in text


def test_artifacts_contain_no_raw_context_model_or_provider_markers(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = _artifact_text(output_dir).casefold()

    assert "raw_context" not in text
    assert "raw_model_output" not in text
    assert "raw_provider_envelope" not in text


def test_artifacts_contain_no_secret_private_markers(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = _artifact_text(output_dir).casefold()

    assert "secret_state_refs" not in text
    assert "private_notes" not in text
    assert "ai_player_secret_marker" not in text


def test_artifacts_contain_no_direct_mutate_approve_table_loop_markers(tmp_path: Path) -> None:
    _, _, _, output_dir = _run(tmp_path)
    text = _strip_allowed_boundary_phrases(_artifact_text(output_dir))

    assert "execute_directly" not in text
    assert "mutate_state" not in text
    assert "authoritative_apply" not in text
    assert "enqueue_review" not in text
    assert "approve_action" not in text
    assert "table_loop" not in text


def test_cli_does_not_use_default_data_coc_runner_db(tmp_path: Path) -> None:
    code, _, stderr, _ = _run(
        tmp_path,
        db_url="sqlite:///D:/dev/coc7thrunner/data/coc_runner.db",
        create_db=False,
    )

    assert code == 2
    assert "production_db_path_rejected" in stderr


def test_outputs_do_not_contain_data_coc_runner_db(tmp_path: Path) -> None:
    code, stdout, _, output_dir = _run(tmp_path)
    text = (stdout + _artifact_text(output_dir)).replace("\\", "/").casefold()

    assert code == 0
    assert "data/coc_runner.db" not in text


def test_cli_has_no_provider_shim_model_import() -> None:
    source = _source_text()

    assert "local_provider_generate_shim" not in source
    assert "ProviderModelAgent" not in source
    assert "AiModelOutputAdapter" not in source
    assert "llama" not in source.casefold()
    assert "ollama" not in source.casefold()


def test_cli_has_no_session_service_review_approve_table_loop_import() -> None:
    source = _source_text()

    assert "SessionService" not in source
    assert "repository" not in source.casefold()
    assert "review_service" not in source
    assert "approve_service" not in source
    assert "table_loop_service" not in source


def test_cli_has_no_api_or_ui_import() -> None:
    source = _source_text()

    assert "fastapi" not in source.casefold()
    assert "from coc_runner.api" not in source
    assert "routes" not in source.casefold()
    assert "electron" not in source.casefold()


def _args(
    output_dir: Path,
    db_url: str,
    **overrides: object,
) -> list[str]:
    payload = {
        "db_url": db_url,
        "session_id": SESSION_ID,
        "keeper_actor": "keeper",
        "player_actor": "investigator-1",
        "output_dir": str(output_dir),
        "use_real_db_probe": True,
        "fake_visible_summary": True,
        "fake_dry_run": True,
        "shadow_preview_ack": True,
        "drift_warning_ack": True,
        "dry_run_only": True,
        "no_auto_approve": True,
        "no_table_loop": True,
        "no_review_enqueue": True,
        "max_rounds": "1",
    }
    payload.update(overrides)
    args: list[str] = []
    if payload.get("db_url") is not None:
        args.extend(["--db-url", str(payload["db_url"])])
    if payload.get("session_id") is not None:
        args.extend(["--session-id", str(payload["session_id"])])
    if payload.get("keeper_actor") is not None:
        args.extend(["--keeper-actor", str(payload["keeper_actor"])])
    if payload.get("player_actor") is not None:
        args.extend(["--player-actor", str(payload["player_actor"])])
    if payload.get("output_dir") is not None:
        args.extend(["--output-dir", str(payload["output_dir"])])
    if payload.get("use_real_db_probe"):
        args.append("--use-real-db-probe")
    if payload.get("fake_visible_summary"):
        args.append("--fake-visible-summary")
    if payload.get("fake_dry_run"):
        args.append("--fake-dry-run")
    if payload.get("shadow_preview_ack"):
        args.append("--shadow-preview-ack")
    if payload.get("drift_warning_ack"):
        args.append("--drift-warning-ack")
    if payload.get("dry_run_only"):
        args.append("--dry-run-only")
    if payload.get("no_auto_approve"):
        args.append("--no-auto-approve")
    if payload.get("no_table_loop"):
        args.append("--no-table-loop")
    if payload.get("no_review_enqueue"):
        args.append("--no-review-enqueue")
    if payload.get("max_rounds") is not None:
        args.extend(["--max-rounds", str(payload["max_rounds"])])
    if payload.get("simulate_db_post_mutation"):
        args.append("--simulate-db-post-mutation")
    args.extend(str(value) for value in payload.get("extra_args", ()))
    return args


def _run(
    tmp_path: Path,
    **overrides: object,
) -> tuple[int, str, str, Path]:
    db_path = tmp_path / "phase16n-session.db"
    output_dir = tmp_path / "artifacts"
    create_db = bool(overrides.pop("create_db", True))
    db_url_value = overrides.pop("db_url", _db_url(db_path))
    db_url = None if db_url_value is None else str(db_url_value)
    if create_db:
        _write_session_db(db_path)
    stdout = StringIO()
    stderr = StringIO()
    code = run_ai_sandbox_one_round_real_db_fake_dry_run_smoke(
        _args(output_dir, db_url, **overrides),
        stdout=stdout,
        stderr=stderr,
    )
    return code, stdout.getvalue(), stderr.getvalue(), output_dir


def _write_session_db(
    path: Path,
    *,
    session_id: str = SESSION_ID,
    current_version: int = BASE_STATE_VERSION,
    session_json: str | None = None,
) -> None:
    payload = session_json or json.dumps(
        {
            "session_id": session_id,
            "state_version": current_version,
            "draft_actions": [],
            "reviewed_actions": [],
            "authoritative_actions": [],
            "scene": "safe tmp fixture",
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL, session_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO sessions (session_id, current_version, session_json) VALUES (?, ?, ?)",
            (session_id, current_version, payload),
        )


def _db_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _read_model(output_dir: Path) -> dict[str, object]:
    return json.loads((output_dir / "live-shadow-loop-read-model.json").read_text(encoding="utf-8"))


def _artifact_text(output_dir: Path) -> str:
    if not output_dir.exists():
        return ""
    return "\n".join(
        path.read_text(encoding="utf-8")
        for path in output_dir.glob("live-shadow-loop-*")
        if path.is_file() and path.suffix in {".json", ".md", ".html"}
    )


def _strip_allowed_boundary_phrases(text: str) -> str:
    normalized = text.casefold()
    for phrase in (
        "no_auto_approve",
        "no auto approve",
        "no-auto-approve",
        "no_table_loop",
        "no table-loop",
        "no table loop",
        "no-table-loop",
    ):
        normalized = normalized.replace(phrase, "")
    return normalized


def _source_text() -> str:
    return Path(ai_sandbox_one_round_real_db_fake_dry_run_smoke.__file__).read_text(encoding="utf-8")
