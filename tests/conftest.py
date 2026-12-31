from __future__ import annotations

import gc
import shutil
import time
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.main import create_app


@pytest.fixture
def client() -> TestClient:
    base_dir = Path("test-artifacts")
    base_dir.mkdir(exist_ok=True)
    run_dir = base_dir / f"coc_runner_test_{uuid4().hex}"
    run_dir.mkdir()
    db_path = run_dir / "coc_runner_test.db"
    app = create_app(Settings(db_url=f"sqlite:///{db_path.as_posix()}"))
    with TestClient(app) as test_client:
        yield test_client
    # Not ignore_errors: a leaked SQLite handle once left 1.6 million folders behind.
    # A virus scanner may hold a new file for a moment, a leak holds it for good. Several clients closing one app at
    # once leave a connection in a pool that is already thrown away; that one closes when it is collected.
    deadline = time.monotonic() + 15
    while True:
        try:
            shutil.rmtree(run_dir)
            return
        except PermissionError:
            if time.monotonic() > deadline:
                raise
            gc.collect()
            time.sleep(0.25)
