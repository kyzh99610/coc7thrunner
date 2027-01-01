from __future__ import annotations

from contextlib import closing
import multiprocessing
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.errors import ConflictError
from coc_runner.domain.models import SessionStatus
from coc_runner.infrastructure.database import Database
from coc_runner.infrastructure.repositories import SqlAlchemySessionRepository
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario


def _db_url(db_path: str | Path) -> str:
    return f"sqlite:///{Path(db_path).as_posix()}"


def _start_body(session_id: str) -> dict[str, Any]:
    scenario = make_scenario()
    scenario["scenario_id"] = "scenario.cross-process-safety"
    return {
        "session_id": session_id,
        "keeper_name": "并发主持人",
        "language_preference": "zh-CN",
        "scenario": scenario,
        "participants": [make_participant("investigator-1", "并发调查员")],
    }


def _service_start_worker(
    db_path: str,
    body: dict[str, Any],
    ready_queue,
    start_event,
    result_queue,
) -> None:
    try:
        app = create_app(Settings(db_url=_db_url(db_path)))
        with TestClient(app) as client:
            ready_queue.put("ready")
            if not start_event.wait(20):
                raise TimeoutError("service start race was not released")
            response = client.post("/sessions/start", json=body)
            result_queue.put(
                {
                    "status_code": response.status_code,
                    "session_id": response.json().get("session_id"),
                }
            )
    except BaseException as exc:  # pragma: no cover - reported to the parent process
        result_queue.put({"error": f"{type(exc).__name__}: {exc}"})


def _cas_save_worker(
    db_path: str,
    session_id: str,
    ready_queue,
    start_event,
    result_queue,
) -> None:
    database = Database(_db_url(db_path))
    repository = SqlAlchemySessionRepository(database.session_factory)
    try:
        session = repository.get(session_id)
        if session is None:
            raise LookupError(session_id)
        expected_version = session.state_version
        session.status = SessionStatus.ACTIVE
        session.state_version += 1
        session.updated_at = datetime.now(timezone.utc)
        ready_queue.put("ready")
        if not start_event.wait(20):
            raise TimeoutError("CAS race was not released")
        repository.save(
            session,
            reason="cross_process_cas_test",
            expected_version=expected_version,
        )
        result_queue.put({"result": "saved"})
    except ConflictError as exc:
        result_queue.put({"result": "conflict", "detail": str(exc)})
    except BaseException as exc:  # pragma: no cover - reported to the parent process
        result_queue.put({"error": f"{type(exc).__name__}: {exc}"})
    finally:
        database.engine.dispose()


def _hold_write_lock(db_path: str, ready_queue, release_event) -> None:
    connection = sqlite3.connect(db_path, timeout=0.1)
    try:
        connection.execute("BEGIN IMMEDIATE")
        ready_queue.put("locked")
        release_event.wait(20)
        connection.rollback()
    finally:
        connection.close()


def _open_uncommitted_transaction(
    db_path: str,
    session_id: str,
    ready_queue,
) -> None:
    connection = sqlite3.connect(db_path, timeout=1.0)
    try:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT session_json FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        if row is None:
            raise LookupError(session_id)
        connection.execute(
            "UPDATE sessions SET current_version = current_version + 50 "
            "WHERE session_id = ?",
            (session_id,),
        )
        connection.execute(
            "INSERT INTO session_snapshots "
            "(snapshot_id, session_id, version, reason, session_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                "snapshot-interrupted-process",
                session_id,
                51,
                "interrupted_process_test",
                row[0],
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        ready_queue.put("uncommitted")
        time.sleep(60)
    finally:
        connection.close()


def _initialize_schema(db_path: Path) -> None:
    database = Database(_db_url(db_path))
    try:
        database.create_all()
    finally:
        database.engine.dispose()


def _seed_session(db_path: Path, session_id: str) -> None:
    app = create_app(Settings(db_url=_db_url(db_path)))
    with TestClient(app) as client:
        response = client.post("/sessions/start", json=_start_body(session_id))
        assert response.status_code == 201


def _table_count(db_path: Path, table: str, *, session_id: str) -> int:
    with closing(sqlite3.connect(db_path)) as connection, connection:
        row = connection.execute(
            f"SELECT COUNT(*) FROM {table} WHERE session_id = ?",  # noqa: S608
            (session_id,),
        ).fetchone()
    assert row is not None
    return int(row[0])


def _session_version(db_path: Path, session_id: str) -> int:
    with closing(sqlite3.connect(db_path)) as connection, connection:
        row = connection.execute(
            "SELECT current_version FROM sessions WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    assert row is not None
    return int(row[0])


def _assert_sqlite_healthy(db_path: Path) -> None:
    with closing(sqlite3.connect(db_path)) as connection, connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []


def _spawn_pair(target, args: tuple[Any, ...]) -> list[dict[str, Any]]:
    context = multiprocessing.get_context("spawn")
    ready_queue = context.Queue()
    result_queue = context.Queue()
    start_event = context.Event()
    processes = [
        context.Process(
            target=target,
            args=(*args, ready_queue, start_event, result_queue),
        )
        for _ in range(2)
    ]
    try:
        for process in processes:
            process.start()
        assert [ready_queue.get(timeout=30) for _ in processes] == ["ready", "ready"]
        start_event.set()
        results = [result_queue.get(timeout=30) for _ in processes]
        for process in processes:
            process.join(timeout=30)
            assert process.exitcode == 0
        return results
    finally:
        start_event.set()
        for process in processes:
            if process.is_alive():
                process.terminate()
            process.join(timeout=5)
        ready_queue.close()
        result_queue.close()


def test_same_session_id_setup_race_denies_uncredentialed_second_process(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "same-session-create.db"
    session_id = "session-cross-process-create"
    _initialize_schema(db_path)

    results = _spawn_pair(
        _service_start_worker,
        (str(db_path), _start_body(session_id)),
    )

    assert all("error" not in result for result in results), results
    assert sorted(result["status_code"] for result in results) == [201, 403], results
    assert {result["session_id"] for result in results} == {session_id, None}
    assert _table_count(db_path, "sessions", session_id=session_id) == 1
    assert _table_count(db_path, "session_snapshots", session_id=session_id) == 1
    _assert_sqlite_healthy(db_path)


def test_same_session_id_with_changed_setup_payload_fails_closed(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "changed-session-create.db"
    session_id = "session-changed-create"
    original = _start_body(session_id)
    app = create_app(Settings(db_url=_db_url(db_path)))

    with TestClient(app) as client:
        assert client.post("/sessions/start", json=original).status_code == 201

        changed_scenario = {**original, "scenario": dict(original["scenario"])}
        changed_scenario["scenario"]["title"] = "同 ID 的不同场景"
        assert client.post("/sessions/start", json=changed_scenario).status_code == 409

        changed_participant = {
            **original,
            "participants": [dict(original["participants"][0])],
        }
        changed_participant["participants"][0]["character"] = dict(
            original["participants"][0]["character"]
        )
        changed_participant["participants"][0]["character"]["occupation"] = (
            "同名但不同职业"
        )
        assert client.post("/sessions/start", json=changed_participant).status_code == 409

    assert _table_count(db_path, "sessions", session_id=session_id) == 1
    assert _table_count(db_path, "session_snapshots", session_id=session_id) == 1
    _assert_sqlite_healthy(db_path)


def test_atomic_compare_and_swap_allows_one_cross_process_writer(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "same-version-cas.db"
    session_id = "session-cross-process-cas"
    _seed_session(db_path, session_id)

    results = _spawn_pair(_cas_save_worker, (str(db_path), session_id))

    assert all("error" not in result for result in results), results
    assert sorted(result["result"] for result in results) == ["conflict", "saved"]
    assert _session_version(db_path, session_id) == 2
    assert _table_count(db_path, "session_snapshots", session_id=session_id) == 2
    _assert_sqlite_healthy(db_path)


def test_short_cross_process_lock_fails_closed_without_business_retry(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "busy-lock.db"
    session_id = "session-cross-process-lock"
    _seed_session(db_path, session_id)
    database = Database(_db_url(db_path))
    repository = SqlAlchemySessionRepository(database.session_factory)
    session = repository.get(session_id)
    assert session is not None
    expected_version = session.state_version
    session.status = SessionStatus.ACTIVE
    session.state_version += 1
    session.updated_at = datetime.now(timezone.utc)

    context = multiprocessing.get_context("spawn")
    ready_queue = context.Queue()
    release_event = context.Event()
    holder = context.Process(
        target=_hold_write_lock,
        args=(str(db_path), ready_queue, release_event),
    )
    holder.start()
    try:
        assert ready_queue.get(timeout=20) == "locked"
        started_at = time.monotonic()
        with pytest.raises(ConflictError, match="database_temporarily_busy"):
            repository.save(
                session,
                reason="busy_lock_test",
                expected_version=expected_version,
            )
        elapsed = time.monotonic() - started_at
        assert elapsed < Database.SQLITE_BUSY_TIMEOUT_SECONDS + 3, "it waits once, and does not try again"
    finally:
        release_event.set()
        holder.join(timeout=10)
        if holder.is_alive():
            holder.terminate()
            holder.join(timeout=5)
        ready_queue.close()
        database.engine.dispose()

    assert holder.exitcode == 0
    assert _session_version(db_path, session_id) == 1
    assert _table_count(db_path, "session_snapshots", session_id=session_id) == 1
    _assert_sqlite_healthy(db_path)


def test_killed_writer_rolls_back_uncommitted_session_and_snapshot(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "interrupted-transaction.db"
    session_id = "session-interrupted-transaction"
    _seed_session(db_path, session_id)
    before_version = _session_version(db_path, session_id)
    before_snapshots = _table_count(
        db_path,
        "session_snapshots",
        session_id=session_id,
    )

    context = multiprocessing.get_context("spawn")
    ready_queue = context.Queue()
    writer = context.Process(
        target=_open_uncommitted_transaction,
        args=(str(db_path), session_id, ready_queue),
    )
    writer.start()
    try:
        assert ready_queue.get(timeout=20) == "uncommitted"
        writer.terminate()
        writer.join(timeout=10)
        assert not writer.is_alive()
    finally:
        if writer.is_alive():
            writer.terminate()
            writer.join(timeout=5)
        ready_queue.close()

    assert _session_version(db_path, session_id) == before_version
    assert (
        _table_count(db_path, "session_snapshots", session_id=session_id)
        == before_snapshots
    )
    with closing(sqlite3.connect(db_path)) as connection, connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM session_snapshots WHERE snapshot_id = ?",
            ("snapshot-interrupted-process",),
        ).fetchone() == (0,)
    _assert_sqlite_healthy(db_path)


def test_database_connections_enable_foreign_keys_and_bounded_busy_timeout(
    tmp_path: Path,
) -> None:
    database = Database(_db_url(tmp_path / "connection-pragmas.db"))
    try:
        database.create_all()
        with database.engine.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
            assert connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one() == 5000
    finally:
        database.engine.dispose()
