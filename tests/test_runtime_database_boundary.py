from __future__ import annotations

from contextlib import closing
from pathlib import Path
import sqlite3

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import DEFAULT_LOCAL_DB_URL, Settings, get_settings
from coc_runner.infrastructure.database import Database
from coc_runner.main import create_app


def test_default_app_uses_isolated_local_database(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    assert Settings().db_url == DEFAULT_LOCAL_DB_URL
    assert "build-artifacts/local-app" in DEFAULT_LOCAL_DB_URL
    assert "data/coc_runner.db" not in DEFAULT_LOCAL_DB_URL

    with TestClient(
        create_app(Settings()),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 42000),
    ) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/app/setup").status_code == 200
        created = client.post(
            "/app/setup",
            data={
                "start_request_id": "a" * 32,
                "keeper_name": "隔离库主持人",
                "scenario_template": "whispering_guesthouse",
                "investigator_1_name": "林舟",
            },
            headers={"origin": "http://127.0.0.1:8765"},
            follow_redirects=False,
        )
        assert created.status_code == 303
        assert created.headers["location"].startswith("/app/sessions/")

    assert (tmp_path / "build-artifacts" / "local-app" / "coc_runner.sqlite").is_file()
    assert not (tmp_path / "data" / "coc_runner.db").exists()


def test_environment_default_uses_isolated_local_database(monkeypatch) -> None:
    monkeypatch.delenv("COC_RUNNER_DB_URL", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().db_url == DEFAULT_LOCAL_DB_URL
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    "variant",
    ["relative", "absolute", "encoded", "uri_relative", "uri_absolute", "uri_encoded"],
)
def test_protected_database_url_is_rejected_before_directory_creation(
    tmp_path: Path,
    monkeypatch,
    variant: str,
) -> None:
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "data" / "coc_runner.db"
    absolute_url = f"sqlite:///{target.as_posix()}"
    urls = {
        "relative": "sqlite:///./data/coc_runner.db",
        "absolute": absolute_url,
        "encoded": absolute_url.replace("/data/", "/%64ata/"),
        "uri_relative": "sqlite:///file:./data/coc_runner.db?mode=rwc&uri=true",
        "uri_absolute": f"sqlite:///file:{target.as_posix()}?mode=rwc&uri=true",
        "uri_encoded": "sqlite:///file:./%64ata/coc_runner.db?mode=rwc&uri=true",
    }
    with pytest.raises(ValueError, match="read-only"):
        Database(urls[variant])
    with pytest.raises(ValueError, match="read-only"):
        create_app(Settings(db_url=urls[variant]))
    assert not target.parent.exists()


def test_explicit_isolated_database_still_boots(tmp_path: Path) -> None:
    target = tmp_path / "isolated" / "sessions.sqlite"
    with TestClient(create_app(Settings(db_url=f"sqlite:///{target.as_posix()}"))) as client:
        assert client.get("/healthz").status_code == 200
    assert target.is_file()


@pytest.mark.parametrize("variant", ["absolute", "pysqlite", "uri-relative", "uri-absolute"])
def test_runtime_rejects_hardlink_before_constructing_engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variant: str) -> None:
    monkeypatch.chdir(tmp_path)
    original = tmp_path / "data" / "coc_runner.db"
    original.parent.mkdir()
    alias = tmp_path / "new games.sqlite"
    marker = b"disposable boundary test"
    original.write_bytes(marker)
    try:
        alias.hardlink_to(original)
    except OSError:
        pytest.skip("Hard link creation is unavailable on this host")
    urls = {
        "absolute": f"sqlite:///{alias.as_posix()}",
        "pysqlite": f"sqlite+pysqlite:///{alias.as_posix()}",
        "uri-relative": "sqlite:///file:./new%20games.sqlite?mode=rw&uri=true",
        "uri-absolute": f"sqlite:///{alias.as_uri()}?mode=rw&uri=true",
    }
    def unexpected_engine(*_: object, **__: object) -> None:
        pytest.fail("Attempted to construct an engine for the shared file")
    monkeypatch.setattr("coc_runner.infrastructure.database.create_engine", unexpected_engine)
    assert alias.samefile(original)
    with pytest.raises(ValueError, match="硬链接"):
        Database(urls[variant])
    with pytest.raises(ValueError, match="硬链接"):
        create_app(Settings(db_url=urls[variant]))
    assert original.read_bytes() == marker


def test_runtime_rechecks_path_before_connecting(tmp_path: Path) -> None:
    original = tmp_path / "original.sqlite"
    alias = tmp_path / "late.sqlite"
    with closing(sqlite3.connect(original)) as fixture:
        fixture.execute("CREATE TABLE preserved (id INTEGER)")
        fixture.commit()
    before = original.read_bytes()
    database = Database(f"sqlite:///{alias.as_posix()}")
    try:
        try:
            alias.hardlink_to(original)
        except OSError:
            pytest.skip("Hard link creation is unavailable on this host")
        assert alias.samefile(original)
        with pytest.raises(ValueError, match="硬链接"):
            database.create_all()
        assert original.read_bytes() == before
    finally:
        database.engine.dispose()


def test_isolated_escaped_sqlite_uri_still_boots(tmp_path: Path) -> None:
    independent = tmp_path / "isolated games" / "workcopy.sqlite"
    with TestClient(create_app(Settings(db_url=f"sqlite:///{independent.as_uri()}?mode=rwc&uri=true"))) as client:
        assert client.get("/healthz").json() == {"status": "ok"}
    assert independent.is_file()
