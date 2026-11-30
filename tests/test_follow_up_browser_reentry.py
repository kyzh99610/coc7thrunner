from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from httpx import Response
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.test_original_scenario_follow_up import _completed_source, _create_follow_up, _form, _prefix
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


CONTINUE = {"intent": "continue-previous"}
BUTTON = "id=\"continue-investigator-seat\""
ACTOR = "investigator-1"
RETIRED = "investigator-3"


def join_with_code(keeper: TestClient, player: TestClient, sid: str, actor: str, origin: str = LOCAL_ORIGIN) -> None:
    path = f"/app/sessions/{sid}/join"
    access = keeper.app.state.session_role_access
    assert player.get(path).status_code == 200
    result = player.post(path, data={"code": access.code_for(sid, actor)}, headers={"origin": origin},
                         follow_redirects=False)
    assert result.status_code == 303


def claim(client: TestClient, sid: str, **fields: str) -> Response:
    return client.post(f"/app/sessions/{sid}/join", data=CONTINUE | fields,
                       headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)


@pytest.mark.parametrize("allowed", [False, True])
def test_only_explicit_keeper_permission_continues_same_browser_without_opening_other_roles(
    client: TestClient, allowed: bool,
) -> None:
    previous = _completed_source(client, 4)
    form = _form(client, previous)
    if allowed:
        form["previous_browser_join_allowed"] = "true"
    child = _create_follow_up(client, previous, form)
    base = f"/app/sessions/{child}"
    access = client.app.state.session_role_access
    repository = client.app.state.session_service.repository
    assert repository.get(child).continuity.previous_browser_join_allowed is allowed
    changed = form | {"previous_browser_join_allowed": "" if allowed else "true"}
    assert client.post(_prefix(previous) + "/create", data=changed).status_code == 409
    with _network_client(client.app) as player:
        assert BUTTON not in player.get(base + "/join").text
        assert claim(player, child).status_code == 403
        join_with_code(client, player, previous, ACTOR)
        already = repository.get(child)
        page = player.get(base + "/join")
        assert (BUTTON in page.text) is allowed
        assert access.code_for(child, ACTOR) not in page.text
        assert player.get(base + f"/investigator/{ACTOR}").status_code == 403
        assert claim(player, child, actor_id="keeper").status_code == 403
        result = claim(player, child)
        assert result.status_code == (303 if allowed else 403)
        assert repository.get(child) == already
        if allowed:
            assert result.headers["location"] == base + f"/investigator/{ACTOR}"
            assert "httponly" in result.headers["set-cookie"].lower()
            assert "samesite=strict" in result.headers["set-cookie"].lower()
            assert access.code_for(child, ACTOR) not in result.text + result.headers["location"]
            assert player.get(result.headers["location"]).status_code == 200
            archive = player.get(result.headers["location"] + "/case-history")
            assert archive.status_code == 200 and "两张凭条时间不同" in archive.text
            assert player.get(base + "/keeper").status_code == 403
            assert player.get(base + "/investigator/investigator-2").status_code == 403


def test_retired_seat_and_keeper_cannot_inherit_a_linked_investigator_role(client: TestClient) -> None:
    previous = _completed_source(client, 4)
    form = _form(client, previous) | {
        "previous_browser_join_allowed": "true", f"roster_{RETIRED}": "retire",
        f"retirement_reason_{RETIRED}": "Keeper 与当事人确认旧案到此结束。", "roster_change_confirmed": "true",
        "replacement_1_name": "候补调查员",
    }
    child = _create_follow_up(client, previous, form)
    for actor in (RETIRED, "keeper"):
        with _network_client(client.app) as browser:
            join_with_code(client, browser, previous, actor)
            assert BUTTON not in browser.get(f"/app/sessions/{child}/join").text
            assert claim(browser, child).status_code == 403
    with _network_client(client.app) as browser:
        join_with_code(client, browser, previous, ACTOR)
        join_with_code(client, browser, child, "investigator-2")
        assert claim(browser, child).status_code == 403
        assert browser.get(f"/app/sessions/{child}/investigator/investigator-2").status_code == 200


@pytest.mark.parametrize("rotated_case", ["source", "destination"])
def test_switching_codes_before_claim_disables_the_offer(client: TestClient, rotated_case: str) -> None:
    previous = _completed_source(client, 2)
    child = _create_follow_up(client, previous, _form(client, previous) | {"previous_browser_join_allowed": "true"})
    with _network_client(client.app) as browser:
        join_with_code(client, browser, previous, ACTOR)
        page = f"/app/sessions/{child}/join"
        assert BUTTON in browser.get(page).text
        access = client.app.state.session_role_access
        sid = previous if rotated_case == "source" else child
        access.rotate_code(sid, ACTOR, access.code_for(sid, ACTOR))
        assert claim(browser, child).status_code == 403
        assert BUTTON not in browser.get(page).text
        assert browser.get(f"/app/sessions/{child}/investigator/{ACTOR}").status_code == 403
        join_with_code(client, browser, child, ACTOR)
        assert browser.get(f"/app/sessions/{child}/investigator/{ACTOR}").status_code == 200


def test_same_lan_browser_can_move_to_new_gateway_without_opening_old_or_keeper_paths(tmp_path: Path) -> None:
    path = tmp_path / "local-data" / "campaigns.sqlite"
    path.parent.mkdir()
    settings = Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    host = "192.168.24.8"
    with TestClient(app) as keeper:
        old_id = _completed_source(keeper)
        child_id = _create_follow_up(keeper, old_id, _form(keeper, old_id) | {"previous_browser_join_allowed": "true"})
        old_lan, new_lan = LanInvestigatorAccess(old_id, host, 8443), LanInvestigatorAccess(child_id, host, 8444)
        with TestClient(create_app(settings, investigator_guest=old_lan), base_url=f"https://{old_lan.authority}",
                        client=("192.168.24.15", 42000)) as original:
            join_with_code(keeper, original, old_id, ACTOR, f"https://{old_lan.authority}")
            assert original.get(f"/app/sessions/{old_id}/investigator/{ACTOR}").status_code == 200
            assert original.get(new_lan.join_path).status_code == 403
            previous_cookies = [c for c in original.cookies.jar if c.name.startswith("coc_runner_session_role_")]
            assert len(previous_cookies) == 1
        with TestClient(create_app(settings, investigator_guest=new_lan), base_url=f"https://{new_lan.authority}",
                        client=("192.168.24.15", 42000)) as resumed:
            for cookie in previous_cookies:
                resumed.cookies.jar.set_cookie(cookie)
            assert BUTTON in resumed.get(new_lan.join_path).text
            changed = resumed.post(new_lan.join_path, data=CONTINUE, headers={"origin": f"https://{new_lan.authority}"},
                                   follow_redirects=False)
            assert changed.status_code == 303
            assert resumed.get(changed.headers["location"]).status_code == 200
            assert resumed.get(f"/app/sessions/{old_id}/investigator/{ACTOR}").status_code == 403
            assert resumed.get(f"/app/sessions/{child_id}/keeper").status_code == 403
            assert resumed.get(f"/app/sessions/{child_id}/investigator/investigator-2").status_code == 403
