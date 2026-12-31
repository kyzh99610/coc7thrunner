"""The launcher against the real service: open, stop, restart, back up, restore, recover."""

from contextlib import closing
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import socket
import sqlite3
import subprocess
import sys
import time

import httpx
import pytest

from coc_runner import launcher, launcher_files, launcher_saves
from coc_runner.infrastructure import local_campaign_archive as archive
from coc_runner.launcher_service import KeeperService, clear_old_records
from coc_runner.local_server import ParentWatch, RunRecord, explain_start_failure, listen_locally


@pytest.fixture
def table(tmp_path: Path):
    opened: list[str] = []
    service = KeeperService(tmp_path, opener=lambda url: not opened.append(url))
    service.opened = opened
    yield service
    service.stop()


def start(service: KeeperService) -> httpx.Client:
    assert service.start() and service.wait_until_ready(), service.log_path.read_text(encoding="utf-8")
    origin = f"http://127.0.0.1:{service.port}"
    return httpx.Client(base_url=origin, headers={"origin": origin}, timeout=20)


def open_table(client: httpx.Client, request: str, keeper: str, *names: str) -> str:
    assert client.get("/app/setup").status_code == 200
    created = client.post("/app/setup", data={
        "start_request_id": request * 32, "keeper_name": keeper, "scenario_template": "fog_harbor_bells",
        **{f"investigator_{seat}_name": name for seat, name in enumerate(names, start=1)},
    })
    assert created.status_code == 303, created.text
    assert client.get(created.headers["location"]).status_code == 200
    return created.headers["location"]


def test_a_table_survives_restarts_backups_and_a_broken_save(table: KeeperService, tmp_path: Path) -> None:
    saves = tmp_path / "local-data" / "campaigns.sqlite"
    with start(table) as client:
        first = open_table(client, "b", "本地主持", "调查员甲", "调查员乙")
        assert table.open("/app/sessions") and table.opened[0].startswith(f"http://127.0.0.1:{table.port}/app/open?")
        with httpx.Client(base_url=client.base_url) as outsider:
            assert outsider.get(first).status_code == 403
            assert "调查员甲" not in outsider.get("/app/sessions").text
        backup = archive.create_campaign_backup(tmp_path)
        cookies = client.cookies
        table.stop()
        with pytest.raises(httpx.TransportError):
            client.get("/healthz")

    # Another computer can take the whole campaign over from one file.
    elsewhere = tmp_path / "elsewhere"
    moved = archive.import_campaign_bundle(elsewhere, archive.export_campaign_bundle(tmp_path, tmp_path / "all.cocsave"))
    assert archive.restore_campaign_backup(elsewhere, moved.path).session_count == 1

    with start(table) as client:
        client.cookies = cookies
        assert "调查员甲" in client.get(first).text
        second = open_table(client, "c", "第二局主持", "调查员丙")
        cookies = client.cookies
    table.stop()
    restored = archive.restore_campaign_backup(tmp_path, backup.path)
    assert restored.session_count == 1 and restored.previous_path is not None

    broken = b"not a save any more"
    saves.write_bytes(broken)
    assert table.start() and not table.wait_until_ready()
    assert table.state == "failed" and table.problem == "存档读不出来了。用“恢复”换回一份备份就能继续。"
    assert saves.read_bytes() == broken
    with archive.prepare_campaign_restore(tmp_path, backup.path) as preview:
        assert "现在的存档读不出来" in launcher_saves.restore_question(preview)
        kept = preview.restore().previous_path
    assert kept is not None and kept.read_bytes() == broken

    with start(table) as client:
        client.cookies = cookies
        assert client.get(first).status_code == 200
        assert client.get(second).status_code == 404
    table.stop()
    with closing(sqlite3.connect(saves)) as saved:
        assert saved.execute("SELECT COUNT(*) FROM sessions").fetchone() == (1,)
        assert saved.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert saved.execute("PRAGMA foreign_key_check").fetchall() == []
    assert not (tmp_path / "data").exists()


def test_only_this_computer_can_reach_the_keeper_and_a_taken_port_is_no_problem(table: KeeperService) -> None:
    with listen_locally() as taken:
        port = taken.getsockname()[1]
        with start(table) as client:
            assert client.get("/healthz").status_code == 200
            assert table.port != port
            with socket.create_connection(("127.0.0.1", table.port), timeout=2) as connection:
                assert connection.getpeername()[0] == "127.0.0.1"
    with listen_locally(0) as anywhere:
        assert anywhere.getsockname()[0] == "127.0.0.1" and anywhere.getsockname()[1]


def test_a_service_that_dies_is_reported_and_can_be_started_again(table: KeeperService) -> None:
    start(table).close()
    table._process.kill()
    table._process.wait(timeout=5)
    assert table.poll() == "failed" and "进度都在" in table.problem
    assert not table.open("/app/sessions") and not table.opened
    start(table).close()
    table.stop()
    assert table.state == "stopped" and not list(table.log_path.parent.glob("*.json"))


def test_the_service_ends_with_its_launcher(tmp_path: Path) -> None:
    """Ending the launcher from the task manager must not leave a hidden service behind."""
    script = (
        "import sys, time; from pathlib import Path; from coc_runner.launcher_service import KeeperService\n"
        "service = KeeperService(Path(sys.argv[1])); assert service.start() and service.wait_until_ready()\n"
        "print(service.port, service._process.pid, flush=True); time.sleep(120)"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", script, str(tmp_path)], stdout=subprocess.PIPE, text=True,
        env=launcher_files.child_environment(tmp_path),
    )
    try:
        port, pid = map(int, process.stdout.readline().split())
        service = ParentWatch(pid)
        assert service.alive()
    finally:
        process.kill()
        process.wait(timeout=5)
        process.stdout.close()
    deadline = time.monotonic() + 15
    while service.alive() and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not service.alive()
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", port), timeout=2)


def test_the_program_can_check_itself(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    assert launcher.main(["--root", str(tmp_path), "--check", str(report)]) == 0
    result = json.loads(report.read_text(encoding="utf-8"))
    assert result["ok"] and result["stopped"] and set(result["pages"].values()) == {200}


def test_the_service_only_writes_in_its_own_run_folder(tmp_path: Path) -> None:
    for record, log in ((tmp_path / "x.json", tmp_path / "x.log"), (tmp_path / "local-data/run/x.json", tmp_path / "x.log")):
        with pytest.raises(ValueError):
            launcher.main(["--root", str(tmp_path), "--serve", "--record", str(record), "--log", str(log)])
    assert not any(tmp_path.iterdir())


def test_an_inherited_address_never_decides_which_save_is_opened(tmp_path: Path) -> None:
    production = "sqlite:///D:/elsewhere/data/coc_runner.db"
    env = launcher_files.child_environment(tmp_path, {"COC_RUNNER_DB_URL": production, "KEPT": "1"})
    assert env["COC_RUNNER_DB_URL"] == f"sqlite:///{(tmp_path / 'local-data/campaigns.sqlite').as_posix()}"
    assert env["KEPT"] == "1"


def test_a_redirected_or_doubled_save_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "outside.sqlite"
    outside.write_bytes(b"someone else's file")
    root = tmp_path / "program"
    (root / "local-data").mkdir(parents=True)
    os.link(outside, root / launcher_files.SAVES)
    service = KeeperService(root)
    assert not service.start() and service.state == "failed" and service.problem
    assert outside.read_bytes() == b"someone else's file"
    linked = tmp_path / "linked"
    linked.mkdir()
    try:
        (linked / "local-data").symlink_to(root / "local-data", target_is_directory=True)
    except OSError:
        pytest.skip("this Windows account cannot make links")
    with pytest.raises(ValueError, match="指到了别处"):
        launcher_files.saves_path(linked)


def test_the_packaged_program_keeps_everything_beside_itself(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    program = tmp_path / "克苏鲁跑团桌" / "克苏鲁跑团桌.exe"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(program))
    assert launcher_files.program_root() == program.parent
    assert launcher_files.own_command("--serve") == [str(program), "--serve"]
    assert launcher_files.saves_path(launcher_files.program_root()) == program.parent / "local-data" / "campaigns.sqlite"


def test_run_record_survives_half_written_files_and_old_leftovers(tmp_path: Path) -> None:
    record = RunRecord(tmp_path / launcher_files.RUN_DIRECTORY / "keeper-1.json")
    assert record.read() == {} and not record.stop_asked()
    record.write("ready", port=8000)
    assert record.read() == {"state": "ready", "port": 8000}
    record.path.write_text('{"state": "rea', encoding="utf-8")
    assert record.read() == {}
    record.ask_to_stop()
    assert record.stop_asked()
    clear_old_records(tmp_path)
    assert not record.path.exists() and not record.stop_asked()


def test_start_problems_are_said_plainly() -> None:
    assert "换回一份备份" in explain_start_failure(sqlite3.DatabaseError("file is not a database"))
    assert explain_start_failure(ValueError("端口 8443 有别的程序在用。")) == "端口 8443 有别的程序在用。"
    assert "ZeroDivision" not in explain_start_failure(ZeroDivisionError("ZeroDivision secret"))


def test_every_archive_problem_has_its_own_words() -> None:
    source = Path(archive.__file__).read_text(encoding="utf-8")
    raised = set(re.findall(r'CampaignArchiveError\(\s*"(\w+)"', source)) | set(re.findall(r'error="(\w+)"', source))
    assert len(raised) > 15 and raised <= set(launcher_saves._PROBLEMS)
    assert launcher_saves.describe_archive_problem("something new") == "没有做成，存档没有变。"


def test_the_first_game_of_a_day_is_backed_up_once(table: KeeperService, tmp_path: Path) -> None:
    assert archive.keep_daily_backup(tmp_path) is None
    assert launcher_saves.summarize_saves(tmp_path).text == "还没有团。先开一个，或者试玩看看。"
    with start(table) as client:
        open_table(client, "d", "主持", "林舟")
    table.stop()
    saves, backups = tmp_path / launcher_files.SAVES, tmp_path / launcher_files.BACKUPS
    own = archive.create_campaign_backup(tmp_path).path
    yesterday = (datetime.now() - timedelta(days=1)).timestamp()

    def play_after(path: Path) -> None:
        os.utime(path, (yesterday, yesterday))
        os.utime(saves)

    play_after(own)
    first = archive.keep_daily_backup(tmp_path)
    assert first is not None and first.session_count == 1
    os.utime(saves)
    assert archive.keep_daily_backup(tmp_path) is None  # once a day is enough
    play_after(first.path)
    for number in range(archive.AUTOMATIC_BACKUPS_KEPT + 3):
        for suffix in (".sqlite", ".json"):
            (backups / f"campaigns-auto-2020010{number % 10}T0{number // 10}0000Z-old{suffix}").touch()
        os.utime(backups / f"campaigns-auto-2020010{number % 10}T0{number // 10}0000Z-old.sqlite", (yesterday, yesterday))
    newest = archive.keep_daily_backup(tmp_path)
    kept = sorted(backups.glob("campaigns-auto-*.sqlite"))
    assert newest is not None and newest.path in kept and len(kept) == archive.AUTOMATIC_BACKUPS_KEPT
    assert own.is_file() and all(path.with_suffix(".json").is_file() for path in kept)
    summary = launcher_saves.summarize_saves(tmp_path)
    assert summary.tables == 1 and "《雾港" in summary.text and summary.last_backup is not None


def test_a_second_start_only_brings_the_first_window_forward(tmp_path: Path) -> None:
    if os.name != "nt":
        pytest.skip("named mutexes are a Windows thing")
    assert not launcher.already_open(tmp_path)
    assert launcher.already_open(tmp_path)
    assert not launcher.already_open(tmp_path / "another copy")
