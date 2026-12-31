from __future__ import annotations

import sqlite3

from fastapi.testclient import TestClient

from tests.helpers import start_guesthouse
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_supervised_follow_up_session import _create_source, _follow_up_payload, _resolve_source
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client

SESSION_TABLES = {
    "sessions": "session_id", "session_snapshots": "session_id", "session_checkpoints": "source_session_id",
    "session_role_access": "session_id", "session_role_credentials": "session_id",
    "keeper_review_workcopies": "session_id", "investigator_action_workcopies": "session_id",
}


def _rows(client: TestClient, session_id: str) -> dict[str, int]:
    path = client.app.state.settings.db_url.removeprefix("sqlite:///")
    db = sqlite3.connect(path)
    try:
        return {table: db.execute(f"SELECT count(*) FROM {table} WHERE {column} = ?", (session_id,)).fetchone()[0]
                for table, column in SESSION_TABLES.items()}
    finally:
        db.close()


def test_deleting_a_campaign_leaves_nothing_of_it_and_touches_no_other(client: TestClient) -> None:
    gone, kept = start_guesthouse(client), start_guesthouse(client)
    assert client.post(f"/sessions/{gone}/checkpoints", json={"label": "第一夜"}).status_code == 201
    others = _rows(client, kept)
    assert _rows(client, gone)["session_checkpoints"] == 1

    page = client.get(f"/app/sessions/{gone}")
    assert f'action="/app/sessions/{gone}/delete"' in page.text
    deleted = client.post(f"/app/sessions/{gone}/delete", follow_redirects=False)
    assert deleted.status_code == 303
    home = client.get(deleted.headers["location"])
    assert "删掉了。" in home.text and gone not in home.text and kept in home.text

    assert set(_rows(client, gone).values()) == {0}
    assert _rows(client, kept) == others
    assert client.get(f"/app/sessions/{gone}").status_code == 404
    assert client.post(f"/app/sessions/{gone}/delete").status_code == 404


def test_only_the_keeper_can_delete(client: TestClient) -> None:
    session_id = start_guesthouse(client)
    client.app.state.session_role_access.reserve(session_id)
    with _network_client(client.app) as player, _network_client(client.app) as stranger:
        _join(player, "investigator-1", session_id)
        for person in (player, stranger):
            refused = person.post(f"/app/sessions/{session_id}/delete", headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
            assert refused.status_code in {303, 401, 403}, refused.status_code
            assert _rows(client, session_id)["sessions"] == 1
    with _network_client(client.app) as keeper:
        _join(keeper, "keeper", session_id)
        done = keeper.post(f"/app/sessions/{session_id}/delete", headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
        assert done.status_code == 303
    assert set(_rows(client, session_id).values()) == {0}


def test_the_later_part_of_a_campaign_goes_first(client: TestClient) -> None:
    first = _create_source(client, include_ai=False)
    source = _resolve_source(client, first)
    created = client.post(f"/sessions/{first}/keeper/follow-up", json=_follow_up_payload(source))
    assert created.status_code == 201, created.text
    second = created.json()["session_id"]

    refused = client.post(f"/app/sessions/{first}/delete")
    assert refused.status_code == 409 and "要先删掉后面那场" in refused.text
    assert _rows(client, first)["sessions"] == 1
    assert client.post(f"/app/sessions/{second}/delete", follow_redirects=False).status_code == 303
    assert client.post(f"/app/sessions/{first}/delete", follow_redirects=False).status_code == 303
