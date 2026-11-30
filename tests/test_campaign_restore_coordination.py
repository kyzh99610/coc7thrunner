from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.infrastructure.campaign_database_use import (
    CAMPAIGN_USE_FILE, CampaignDatabaseUseError, campaign_database_use,
)
from coc_runner.infrastructure.local_campaign_archive import (
    CampaignArchiveError, create_campaign_backup, prepare_campaign_restore, restore_campaign_backup,
)
from coc_runner.main import create_app
from tests.test_local_campaign_archive import _campaign_db


def test_running_campaign_service_blocks_restore_preview(tmp_path: Path) -> None:
    db_path = _campaign_db(tmp_path)
    settings = Settings(db_url=f"sqlite:///{db_path.as_posix()}")
    with TestClient(create_app(settings)):
        pass
    selected = create_campaign_backup(tmp_path).path
    with TestClient(create_app(settings)) as client:
        assert client.get("/healthz").status_code == 200
        before = db_path.read_bytes()
        with pytest.raises(CampaignArchiveError, match="campaign_in_use"):
            with prepare_campaign_restore(tmp_path, selected):
                pytest.fail("A running local campaign must not reach the restore confirmation")
        assert db_path.read_bytes() == before


def test_service_started_during_preview_blocks_confirming_until_reopened(tmp_path: Path) -> None:
    db_path = _campaign_db(tmp_path)
    settings = Settings(db_url=f"sqlite:///{db_path.as_posix()}")
    # Start once to initialize the current runtime schema before testing an unchanged save.
    with TestClient(create_app(settings)):
        pass
    selected = create_campaign_backup(tmp_path).path
    with prepare_campaign_restore(tmp_path, selected) as preview:
        with TestClient(create_app(settings)) as running:
            assert running.get("/healthz").status_code == 200
            before = db_path.read_bytes()
            with pytest.raises(CampaignArchiveError, match="campaign_in_use"):
                preview.restore()
            assert db_path.read_bytes() == before
        with pytest.raises(CampaignArchiveError, match="restore_preview_expired"):
            preview.restore()
    with prepare_campaign_restore(tmp_path, selected) as preview:
        assert preview.restore().session_count == 1


def test_two_campaign_runtimes_can_play_but_either_one_blocks_restore(tmp_path: Path) -> None:
    db_path = _campaign_db(tmp_path)
    settings = Settings(db_url=f"sqlite:///{db_path.as_posix()}")
    with TestClient(create_app(settings)) as first:
        with TestClient(create_app(settings)) as second:
            assert first.get("/healthz").status_code == second.get("/healthz").status_code == 200
            selected = create_campaign_backup(tmp_path).path
        before = set(selected.parent.iterdir())
        with pytest.raises(CampaignArchiveError, match="campaign_in_use"):
            restore_campaign_backup(tmp_path, selected)
        assert set(selected.parent.iterdir()) == before
    assert restore_campaign_backup(tmp_path, selected).session_count == 1


def test_restore_lease_blocks_campaign_creation_but_not_a_different_installation(tmp_path: Path) -> None:
    campaign = tmp_path / "one/local-data/campaigns.sqlite"
    other = tmp_path / "other/local-data/campaigns.sqlite"
    settings = Settings(db_url=f"sqlite:///{campaign.as_posix()}")
    with campaign_database_use(campaign, exclusive=True):
        with pytest.raises(ValueError, match="本地团正在恢复"):
            with TestClient(create_app(settings)):
                pytest.fail("The application started while the maintenance lock was held")
        assert not campaign.exists()
        with TestClient(create_app(Settings(db_url=f"sqlite:///{other.as_posix()}"))) as client:
            assert client.get("/healthz").status_code == 200
            assert other.exists()
    with TestClient(create_app(settings)):
        assert campaign.exists()


@pytest.mark.parametrize("unsafe", ["hardlink", "wal", "unrelated"])
def test_unsafe_coordination_storage_never_grants_a_restore_lease(tmp_path: Path, unsafe: str) -> None:
    campaign = tmp_path / "local-data/campaigns.sqlite"
    campaign.parent.mkdir()
    coord = campaign.parent / CAMPAIGN_USE_FILE
    if unsafe == "hardlink":
        outside = tmp_path / "another-file.sqlite"
        outside.write_bytes(b"do not touch the aliased payload")
        os.link(outside, coord)
    elif unsafe == "wal":
        with closing(sqlite3.connect(coord)) as db:
            assert db.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
    else:
        coord.write_bytes(b"not a coordination file")
    before = coord.read_bytes()
    with pytest.raises(CampaignDatabaseUseError, match="unsafe_campaign_use_file"):
        with campaign_database_use(campaign, exclusive=True):
            pytest.fail("An unsafe coordination file granted a restore lease")
    assert coord.read_bytes() == before
    assert not campaign.exists()
