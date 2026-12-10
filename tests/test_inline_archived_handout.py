from fastapi.testclient import TestClient

from tests.test_archived_authored_handout import HIDDEN_HANDOUT, prepare_handout_follow_up
from tests.test_authored_clue_handouts import HANDOUT, QUERY
from tests.test_investigator_navigation_and_recap import _join
from tests.test_investigator_travel_request import state
from tests.test_web_session_role_access import _network_client


def test_search_lists_handout_without_reading_it_and_detail_checks_own_archive(client: TestClient) -> None:
    parent, child, actors = prepare_handout_follow_up(client)
    owner, peer, other, replacement = actors
    before = state(client, child)
    endpoint = f"/app/sessions/{child}/investigator"
    key = ""
    for actor in (owner, peer, other, replacement):
        with _network_client(client.app) as browser:
            _join(browser, actor, child)
            archive = f"{endpoint}/{actor}/case-history"
            original = browser.get(archive, params={"picker": "true", "q": QUERY})
            assert original.status_code == 200 and original.json()["total"] == 0
            lookup = browser.get(archive, params={"picker": "true", "search_handouts": "true", "q": QUERY})
            assert lookup.status_code == 200 and lookup.headers["Cache-Control"] == "no-store"
            assert QUERY not in lookup.text and HIDDEN_HANDOUT not in lookup.text
            own = actor in (owner, peer)
            assert lookup.json()["total"] == int(own)
            if own:
                result, = lookup.json()["items"]
                assert result["handout_available"] is True
                if key:
                    assert result["key"] == key
                key = result["key"]
            detail = browser.get(archive, params={"picker": "true", "handout_key": key})
            assert detail.status_code == (200 if own else 404)
            assert detail.headers["Cache-Control"] == "no-store" and detail.headers["Vary"] == "Cookie"
            if own:
                assert detail.json() == {"session_id": child, "viewer_id": actor, "key": key, "text": HANDOUT}
            else:
                assert QUERY not in detail.text
            assert HIDDEN_HANDOUT not in detail.text
            assert browser.get(archive, params={"picker": "true", "handout_key": key},
                               headers={"sec-fetch-site": "cross-site"}).status_code == 403
            assert browser.get(archive, params={"picker": "true", "handout_key": key,
                                                "reference_key": key}).status_code == 400
            assert browser.get(f"{endpoint}/{other if actor == owner else owner}/case-history",
                               params={"picker": "true", "handout_key": key}).status_code == 403
            assert browser.get(f"/app/sessions/{parent}/investigator/{actor}/recap").status_code == 403
    assert state(client, child) == before
