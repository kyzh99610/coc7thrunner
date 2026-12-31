"""The Keeper opens the table from the launcher, in whatever browser, however long it has been."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from coc_runner.api.host_access import know_the_host
from coc_runner.config import Settings
from coc_runner.host_key import Tickets, keep_host_key, open_path
from coc_runner.launcher_service import KeeperService
from coc_runner.main import create_app
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client, _setup_payload
from tests.helpers import opened_session


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'host.sqlite').as_posix()}", local_llm_enabled=False))
    know_the_host(app, keep_host_key(tmp_path / "keeper-key.txt"))
    return app


def new_campaign(browser: TestClient) -> str:
    assert browser.get("/app/setup").status_code == 200
    made = browser.post("/app/setup", data=_setup_payload(), headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert made.status_code == 303, made.text
    return opened_session(made)


def test_any_browser_the_launcher_opens_belongs_to_the_keeper(app: FastAPI) -> None:
    with _network_client(app) as first, _network_client(app) as second, _network_client(app) as stranger:
        sid = new_campaign(first)
        keeper = f"/app/sessions/{sid}/keeper"
        assert second.get(keeper).status_code == 403 and second.get("/app/setup").status_code == 403
        link = open_path(app.state.host_key, "/app/sessions")
        opened = second.get(link, follow_redirects=False)
        assert opened.status_code == 303 and opened.headers["location"] == "/app/sessions"
        assert opened.headers["referrer-policy"] == "no-referrer" and app.state.host_key not in link + str(opened.headers)
        assert "我主持的团" in second.get("/app/sessions").text
        assert second.get(keeper).status_code == 200 and second.get("/app/setup").status_code == 200
        join = f"/app/sessions/{sid}/join"
        assert 'value="logout"' in first.get(join).text and 'value="logout"' not in second.get(join).text
        # The address is spent. It is no use to anybody else, and does no harm to the one who has it.
        assert stranger.get(link, follow_redirects=False).status_code == 403
        assert stranger.get(keeper).status_code == 403
        assert second.get(link, follow_redirects=False).status_code == 303


def test_opening_from_the_launcher_undoes_taking_a_player_seat_by_mistake(app: FastAPI) -> None:
    with _network_client(app) as browser:
        sid = new_campaign(browser)
        join = f"/app/sessions/{sid}/join"
        assert browser.get(open_path(app.state.host_key, "/app/sessions")).status_code == 200
        code = app.state.session_role_access.code_for(sid, "investigator-1")
        assert browser.get(join).status_code == 200
        assert browser.post(join, data={"code": code}, headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        assert browser.get(f"/app/sessions/{sid}/keeper").status_code == 403
        assert browser.get(open_path(app.state.host_key, "/app/sessions")).status_code == 200
        assert browser.get(f"/app/sessions/{sid}/keeper").status_code == 200


def test_drafts_written_before_follow_the_keeper_to_every_browser(app: FastAPI) -> None:
    with _network_client(app) as first, _network_client(app) as second:
        assert first.get("/app/scenarios/new").status_code == 200
        saved = first.post("/app/scenarios/workcopies/save", headers={"origin": LOCAL_ORIGIN},
                           data={"title": "潮汐钟", "workcopy_id": "a" * 32, "workcopy_revision": "0"})
        assert saved.status_code == 200, saved.text
        assert "潮汐钟" not in second.get("/app/scenarios/workcopies").text
        for browser in (first, second):
            assert browser.get(open_path(app.state.host_key, "/app/scenarios/workcopies")).status_code == 200
            assert "潮汐钟" in browser.get("/app/scenarios/workcopies").text


@pytest.mark.parametrize("target", ["https://elsewhere.test/", "//elsewhere.test", "/app/../sessions", "/app\\elsewhere",
                                    "/sessions", "/app/a b", "/app/sessions\r\nX: y"])
def test_the_door_leads_only_into_the_table(app: FastAPI, target: str) -> None:
    with _network_client(app) as browser:
        answer = browser.get(open_path(app.state.host_key, target), follow_redirects=False)
        assert answer.status_code == 404 or answer.headers["location"].startswith("/app/")
        assert "elsewhere.test" not in answer.headers.get("location", "")


def test_a_ticket_is_for_one_page_and_a_few_minutes(tmp_path: Path) -> None:
    key = keep_host_key(tmp_path / "deep" / "keeper-key.txt")
    assert keep_host_key(tmp_path / "deep" / "keeper-key.txt") == key
    (tmp_path / "deep" / "keeper-key.txt").write_text("damaged", encoding="ascii")
    assert keep_host_key(tmp_path / "deep" / "keeper-key.txt") != key
    ticket = parse_qs(urlsplit(open_path(key, "/app/setup", now=1000)).query)["ticket"][0]
    assert not Tickets(key).accept(ticket, "/app/sessions", now=1000)
    assert not Tickets(key).accept(ticket, "/app/setup", now=1000 + 601)
    assert not Tickets("0" * 64).accept(ticket, "/app/setup", now=1000)
    tickets = Tickets(key)
    assert tickets.accept(ticket, "/app/setup", now=1300) and not tickets.accept(ticket, "/app/setup", now=1301)


def test_without_a_launcher_there_is_no_such_door(tmp_path: Path) -> None:
    app = create_app(Settings(db_url=f"sqlite:///{(tmp_path / 'plain.sqlite').as_posix()}", local_llm_enabled=False))
    with _network_client(app) as browser:
        assert browser.get(open_path("0" * 64, "/app/sessions"), follow_redirects=False).status_code == 404


def test_the_real_service_recognises_a_new_browser_after_a_restart(tmp_path: Path) -> None:
    service = KeeperService(tmp_path, opener=lambda url: True)
    try:
        for round_ in range(2):
            assert service.start() and service.wait_until_ready()
            with httpx.Client(follow_redirects=True, timeout=20) as browser:
                page = browser.get(service.address("/app/sessions"))
                assert page.status_code == 200 and page.url.path == "/app/sessions"
                if round_ == 0:
                    origin = f"http://127.0.0.1:{service.port}"
                    browser.get(origin + "/app/setup")
                    assert browser.post(origin + "/app/setup", data=_setup_payload(), headers={"origin": origin}).status_code == 200
                else:
                    assert "继续" in page.text and "我主持的团" in page.text
            service.stop()
        assert (tmp_path / "local-data" / "keeper-key.txt").read_text(encoding="ascii") not in service.log_path.read_text(encoding="utf-8")
    finally:
        service.stop()
