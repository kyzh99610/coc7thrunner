from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from coc_runner.application import ai_sandbox_live_db_probe_adapter as db_probe
from coc_runner.application.ai_sandbox_live_db_probe_adapter import (
    AiSandboxLiveDbProbeAdapter,
    AiSandboxLiveDbProbePolicy,
    AiSandboxLiveDbProbeQueryPlan,
    AiSandboxLiveDbProbeSnapshot,
    AiSandboxLiveDbProbeTarget,
    build_read_only_sqlite_uri,
    compare_pre_post,
)


def _target(**overrides: object) -> AiSandboxLiveDbProbeTarget:
    values = {
        "db_url": "sqlite:///tmp/session.db",
        "session_id": "session-1",
        "expected_state_version": None,
    }
    values.update(overrides)
    return AiSandboxLiveDbProbeTarget.build(**values)  # type: ignore[arg-type]


def _codes(result) -> set[str]:
    return {error.code for error in result.errors}


def _snapshot(**overrides: object) -> AiSandboxLiveDbProbeSnapshot:
    values = {
        "session_id": "session-1",
        "state_version": 2,
        "draft_count": 1,
        "reviewed_count": 1,
        "authoritative_count": 1,
        "fingerprint": "fp-1",
        "metadata": {"status": "ok"},
    }
    values.update(overrides)
    return AiSandboxLiveDbProbeSnapshot(**values)  # type: ignore[arg-type]


def _session_payload(*, session_id: str = "session-1", **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "session_id": session_id,
        "state_version": 2,
        "draft_actions": [{"draft_id": "draft-1"}],
        "reviewed_actions": [{"review_id": "review-1"}],
        "authoritative_actions": [{"action_id": "action-1"}],
        "private_notes": "fixture raw state must never appear in metadata",
    }
    payload.update(overrides)
    return payload


def _write_sqlite_db(
    path: Path,
    *,
    session_id: str = "session-1",
    current_version: int = 2,
    session_json: str | None = None,
) -> str:
    with sqlite3.connect(path) as connection:
        connection.execute(
            "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, current_version INTEGER NOT NULL, session_json TEXT NOT NULL)"
        )
        connection.execute(
            "INSERT INTO sessions (session_id, current_version, session_json) VALUES (?, ?, ?)",
            (
                session_id,
                current_version,
                session_json
                if session_json is not None
                else json.dumps(_session_payload(session_id=session_id), ensure_ascii=False),
            ),
        )
    return f"sqlite:///{path}"


def _make_sqlite_db(path: Path, *, session_id: str = "session-1") -> str:
    return _write_sqlite_db(path, session_id=session_id)


def test_valid_sqlite_db_url_validates() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(_target())

    assert result.is_valid is True
    assert result.policy_decision == "allow_read_only_sqlite_probe"


def test_empty_db_url_rejected() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(_target(db_url=""))

    assert "missing_db_url" in _codes(result)


def test_non_sqlite_db_url_rejected() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(_target(db_url="postgresql://db"))

    assert "unsupported_db_url" in _codes(result)


def test_http_or_cloud_db_url_rejected() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(_target(db_url="https://example.com/db"))

    assert "unsupported_db_url" in _codes(result)


def test_missing_session_id_rejected() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(_target(session_id=""))

    assert "missing_session_id" in _codes(result)


def test_path_traversal_rejected_where_applicable() -> None:
    result = AiSandboxLiveDbProbePolicy().validate_target(
        _target(db_url="sqlite:///../unsafe.db")
    )

    assert "unsafe_db_path" in _codes(result)


def test_query_plan_contains_only_select_statements() -> None:
    plan = AiSandboxLiveDbProbeQueryPlan()

    plan.assert_select_only()
    assert all(statement.lstrip().upper().startswith("SELECT") for statement in plan.statements)


def test_query_plan_contains_no_mutating_sql_tokens() -> None:
    plan_text = "\n".join(AiSandboxLiveDbProbeQueryPlan().statements).upper()

    for token in ("INSERT", "UPDATE", "DELETE", "ALTER", "DROP", "CREATE"):
        assert token not in plan_text


def test_snapshot_compare_returns_unchanged_for_identical_snapshots() -> None:
    result = compare_pre_post(_snapshot(), _snapshot())

    assert result.unchanged is True
    assert result.stop_reason is None


def test_snapshot_compare_detects_state_version_change() -> None:
    result = compare_pre_post(_snapshot(), _snapshot(state_version=3))

    assert "state_version" in result.changed_fields
    assert "state_version_changed" in result.violation_codes


def test_snapshot_compare_detects_draft_count_change() -> None:
    result = compare_pre_post(_snapshot(), _snapshot(draft_count=2))

    assert "draft_count" in result.changed_fields
    assert result.stop_reason == "db_mutation_detected"


def test_snapshot_compare_detects_reviewed_count_change() -> None:
    result = compare_pre_post(_snapshot(), _snapshot(reviewed_count=2))

    assert "reviewed_count" in result.changed_fields
    assert result.stop_reason == "db_mutation_detected"


def test_snapshot_compare_detects_authoritative_count_change() -> None:
    result = compare_pre_post(_snapshot(), _snapshot(authoritative_count=2))

    assert "authoritative_count" in result.changed_fields
    assert result.stop_reason == "db_mutation_detected"


def test_snapshot_compare_detects_fingerprint_change() -> None:
    result = compare_pre_post(_snapshot(), _snapshot(fingerprint="fp-2"))

    assert "fingerprint" in result.changed_fields
    assert result.stop_reason == "db_mutation_detected"


def test_compare_result_maps_changed_counts_to_db_mutation_detected() -> None:
    result = compare_pre_post(_snapshot(draft_count=0), _snapshot(draft_count=1))

    assert result.stop_reason == "db_mutation_detected"


def test_session_missing_maps_to_session_missing_violation() -> None:
    result = compare_pre_post(
        _snapshot(),
        AiSandboxLiveDbProbeSnapshot.missing("session-1"),
    )

    assert result.stop_reason == "session_missing"
    assert "session_missing" in result.violation_codes


def test_snapshot_log_metadata_contains_counts_and_fingerprint_only() -> None:
    metadata = _snapshot(metadata={"status": "ok"}).to_log_metadata()

    assert metadata["draft_count"] == 1
    assert metadata["reviewed_count"] == 1
    assert metadata["authoritative_count"] == 1
    assert metadata["fingerprint"] == "fp-1"


def test_snapshot_log_metadata_contains_no_raw_canonical_state() -> None:
    serialized = json.dumps(_snapshot().to_log_metadata(), ensure_ascii=False).casefold()

    assert "session_json" not in serialized
    assert "raw canonical" not in serialized
    assert "private_notes" not in serialized


def test_adapter_exposes_no_mutation_method_names() -> None:
    public_names = {name for name in dir(AiSandboxLiveDbProbeAdapter()) if not name.startswith("_")}

    assert not public_names.intersection(
        {"write", "apply", "approve", "enqueue", "table_loop", "save", "delete"}
    )


def test_read_only_sqlite_uri_helper_uses_mode_ro(tmp_path: Path) -> None:
    uri = build_read_only_sqlite_uri(f"sqlite:///{tmp_path / 'probe.db'}")

    assert uri.startswith("file:")
    assert uri.endswith("?mode=ro")


def test_read_only_sqlite_fixture_cannot_perform_insert(tmp_path: Path) -> None:
    db_path = tmp_path / "probe.db"
    _make_sqlite_db(db_path)
    uri = build_read_only_sqlite_uri(f"sqlite:///{db_path}")

    with sqlite3.connect(uri, uri=True) as connection:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute(
                "INSERT INTO sessions (session_id, current_version, session_json) VALUES ('x', 1, '{}')"
            )


def test_adapter_can_read_counts_from_tiny_sqlite_fixture(tmp_path: Path) -> None:
    db_url = _make_sqlite_db(tmp_path / "probe.db")

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.state_version == 2
    assert result.snapshot.draft_count == 1
    assert result.snapshot.reviewed_count == 1
    assert result.snapshot.authoritative_count == 1


def test_fingerprint_stable_across_json_key_ordering(tmp_path: Path) -> None:
    first_json = '{"session_id":"session-1","state_version":2,"draft_actions":[],"reviewed_actions":[],"authoritative_actions":[{"action_id":"a1","text":"ok"}]}'
    second_json = '{"authoritative_actions":[{"text":"ok","action_id":"a1"}],"reviewed_actions":[],"draft_actions":[],"state_version":2,"session_id":"session-1"}'
    first_db = _write_sqlite_db(tmp_path / "first.db", session_json=first_json)
    second_db = _write_sqlite_db(tmp_path / "second.db", session_json=second_json)

    first = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=first_db))
    second = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=second_db))

    assert first.snapshot is not None
    assert second.snapshot is not None
    assert first.snapshot.fingerprint == second.snapshot.fingerprint


def test_fingerprint_changes_when_authoritative_content_changes(tmp_path: Path) -> None:
    base_payload = _session_payload(authoritative_actions=[{"action_id": "action-1"}])
    changed_payload = _session_payload(authoritative_actions=[{"action_id": "action-2"}])
    first_db = _write_sqlite_db(
        tmp_path / "first.db",
        session_json=json.dumps(base_payload, ensure_ascii=False),
    )
    second_db = _write_sqlite_db(
        tmp_path / "second.db",
        session_json=json.dumps(changed_payload, ensure_ascii=False),
    )

    first = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=first_db))
    second = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=second_db))

    assert first.snapshot is not None
    assert second.snapshot is not None
    assert first.snapshot.fingerprint != second.snapshot.fingerprint


def test_missing_action_arrays_count_as_zero(tmp_path: Path) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        session_json=json.dumps({"session_id": "session-1", "state_version": 2}),
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.draft_count == 0
    assert result.snapshot.reviewed_count == 0
    assert result.snapshot.authoritative_count == 0


def test_null_action_arrays_are_handled_safely(tmp_path: Path) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        session_json=json.dumps(
            {
                "session_id": "session-1",
                "state_version": 2,
                "draft_actions": None,
                "reviewed_actions": None,
                "authoritative_actions": None,
            }
        ),
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.draft_count == 0
    assert result.snapshot.reviewed_count == 0
    assert result.snapshot.authoritative_count == 0


def test_non_list_action_fields_are_handled_as_zero(tmp_path: Path) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        session_json=json.dumps(
            {
                "session_id": "session-1",
                "state_version": 2,
                "draft_actions": {"unexpected": "object"},
                "reviewed_actions": "not-a-list",
                "authoritative_actions": 3,
            }
        ),
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.draft_count == 0
    assert result.snapshot.reviewed_count == 0
    assert result.snapshot.authoritative_count == 0


def test_malformed_session_json_returns_safe_failure(tmp_path: Path) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        session_json='{"private_notes": "do not leak"',
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is False
    assert result.error_code == "db_probe_json_invalid"
    assert result.snapshot is None


def test_raw_session_json_absent_from_failure_metadata(tmp_path: Path) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        session_json='{"private_notes": "AI_PLAYER_SECRET_MARKER raw_context"',
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))
    serialized = json.dumps(result.to_payload(), ensure_ascii=False).casefold()

    assert "private_notes" not in serialized
    assert "ai_player_secret_marker" not in serialized
    assert "raw_context" not in serialized


def test_current_version_json_state_version_mismatch_is_metadata_warning(
    tmp_path: Path,
) -> None:
    db_url = _write_sqlite_db(
        tmp_path / "probe.db",
        current_version=3,
        session_json=json.dumps(_session_payload(state_version=2), ensure_ascii=False),
    )

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.state_version == 3
    assert result.snapshot.metadata == {
        "status": "ok",
        "json_state_version": "2",
        "version_mismatch": "true",
    }


def test_missing_session_returns_structured_session_missing(tmp_path: Path) -> None:
    db_url = _make_sqlite_db(tmp_path / "probe.db", session_id="other-session")

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(_target(db_url=db_url))

    assert result.ok is True
    assert result.snapshot is not None
    assert result.snapshot.session_exists is False
    assert result.snapshot.metadata == {"status": "session_missing"}


def test_adapter_returns_safe_failure_if_table_missing(tmp_path: Path) -> None:
    db_path = tmp_path / "missing-table.db"
    with sqlite3.connect(db_path):
        pass

    result = AiSandboxLiveDbProbeAdapter().try_snapshot(
        _target(db_url=f"sqlite:///{db_path}")
    )

    assert result.ok is False
    assert result.error_code == "db_probe_query_failed"
    assert result.snapshot is None


def test_nonexistent_sqlite_file_fails_safely(tmp_path: Path) -> None:
    result = AiSandboxLiveDbProbeAdapter().try_snapshot(
        _target(db_url=f"sqlite:///{tmp_path / 'missing.db'}")
    )

    assert result.ok is False
    assert result.error_code == "db_probe_query_failed"
    assert result.snapshot is None


def test_windows_style_sqlite_path_can_be_planned() -> None:
    db_url = "sqlite:///C:/tmp/coc-runner/probe.db"

    validation = AiSandboxLiveDbProbePolicy().validate_target(_target(db_url=db_url))
    uri = build_read_only_sqlite_uri(db_url)

    assert validation.is_valid is True
    assert uri.startswith("file:")
    assert uri.endswith("?mode=ro")


def test_module_has_no_session_service_import() -> None:
    source = Path(db_probe.__file__).read_text(encoding="utf-8")

    assert "session_service" not in source
    assert "SessionService" not in source
    assert "SessionRepository" not in source


def test_module_has_no_review_approve_or_table_loop_import() -> None:
    source = Path(db_probe.__file__).read_text(encoding="utf-8")

    assert "ai_table_turn_loop" not in source
    assert "ReviewDraft" not in source
    assert "approve" not in source.casefold()


def test_module_has_no_provider_shim_or_model_import() -> None:
    source = Path(db_probe.__file__).read_text(encoding="utf-8")

    assert "local_provider" not in source
    assert "generate_shim" not in source
    assert "ai_provider_envelope" not in source
    assert "model" not in source.casefold()


def test_module_has_no_api_or_ui_import() -> None:
    source = Path(db_probe.__file__).read_text(encoding="utf-8")

    assert "coc_runner.api" not in source
    assert "electron" not in source.casefold()
    assert "react" not in source.casefold()
