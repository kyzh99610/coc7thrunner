from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from coc_runner.api.lan_investigator_access import LanInvestigatorAccess
from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.api.web_case_memory import CASE_HISTORY_PAGE_SIZE, render_case_history_archive
from coc_runner.config import Settings
from coc_runner.main import create_app
from tests.test_original_scenario_follow_up import _counts, _create_follow_up, _form
from tests.test_paused_turn_reentry import _role
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client
from tests.helpers import opened_session


ACTOR = "investigator-1"
PEER = "investigator-2"
LABEL = "看那场我的回顾"
PERSONAL = {ACTOR: "离开之前，你把自己的那张无字车票交还给了老朋友。", PEER: "你的旧伞就留在那里。"}


def _own(session_id: str, actor: str = ACTOR) -> str:
    return f"/app/sessions/{session_id}/investigator/{actor}"


def _settings(root: Path) -> Settings:
    return Settings(db_url=f"sqlite:///{(root / 'local-data/campaigns.sqlite').as_posix()}", local_llm_enabled=False)


def _new_case(app: FastAPI, keeper: TestClient) -> tuple[str, dict[str, str]]:
    keeper.headers["origin"] = LOCAL_ORIGIN
    assert keeper.get("/app/setup").status_code == 200
    response = keeper.post("/app/setup", follow_redirects=False, data={
        "keeper_name": "行动草稿验证主持", "investigator_1_name": "先到者", "investigator_2_name": "后来者",
        "scenario_template": "whispering_guesthouse",
    })
    assert response.status_code == 303
    sid = opened_session(response)
    assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
    current = app.state.session_service.repository.get(sid)
    assert keeper.post(f"/app/sessions/{sid}/keeper/lifecycle", follow_redirects=False, data={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version, "target_status": "active",
    }).status_code == 303
    return sid, {role: app.state.session_role_access.code_for(sid, role)
                 for role in ("keeper", "investigator-1", "investigator-2")}


@pytest.fixture
def cases(tmp_path: Path) -> Iterator[tuple[TestClient, str, str]]:
    app = create_app(_settings(tmp_path))
    with _network_client(app) as keeper:
        parent, _ = _new_case(app, keeper)
        service = app.state.session_service
        current = service.repository.get(parent)
        ending = keeper.post(f"/app/sessions/{parent}/keeper/scenario-resolution", follow_redirects=False, data={
            "operator_id": current.keeper_id, "expected_state_version": current.state_version,
            "conclusion_id": "conclusion.guesthouse_withdrawal", "resolution_confirmed": "true",
            "public_epilogue": "调查员暂且退出，以后再看。",
            **{"personal_epilogue__" + actor.encode().hex(): value for actor, value in PERSONAL.items()},
        })
        assert ending.status_code == 303
        child = _create_follow_up(keeper, parent, _form(keeper, parent))
        before = (service.repository.get(parent), service.repository.get(child), _counts(keeper))
        yield keeper, parent, child
        assert (service.repository.get(parent), service.repository.get(child), _counts(keeper)) == before


def test_same_browser_can_open_original_private_recap_without_copying_it(cases: tuple[TestClient, str, str]) -> None:
    keeper, parent, child = cases
    access = keeper.app.state.session_role_access
    archive = _own(child) + "/case-history"
    original = _own(parent) + "/recap"
    with _network_client(keeper.app) as player:
        _role(player, child, ACTOR, access.code_for(child, ACTOR))
        no_previous = player.get(archive)
        assert no_previous.status_code == 200 and LABEL not in no_previous.text
        assert player.get(original).status_code == 403
        _role(player, parent, PEER, access.code_for(parent, PEER))
        assert LABEL not in player.get(archive).text
        assert player.get(original).status_code == 403
        original_code = access.code_for(parent, ACTOR)
        _role(player, parent, ACTOR, original_code)
        page = player.get(archive)
        assert f'href="{original}" target="_blank" rel="noopener noreferrer">{LABEL}</a>' in page.text
        assert page.headers["cache-control"] == "no-store" and "Cookie" in page.headers["vary"]
        assert not any(value in page.text for value in (*PERSONAL.values(), original_code))
        assert LABEL not in player.get(archive, params={"picker": "true"}).text
        assert LABEL not in keeper.get(archive).text
        recap = player.get(original)
        assert recap.status_code == 200 and PERSONAL[ACTOR] in recap.text and PERSONAL[PEER] not in recap.text
        assert player.get(_own(parent, PEER) + "/recap").status_code == 403
        access.rotate_code(parent, ACTOR, original_code)
        assert LABEL not in player.get(archive).text
        assert player.get(original).status_code == 403


def test_archive_does_not_migrate_or_grant_a_prior_role(cases: tuple[TestClient, str, str]) -> None:
    keeper, parent, child = cases
    access = keeper.app.state.session_role_access
    with _network_client(keeper.app) as player:
        _role(player, child, ACTOR, access.code_for(child, ACTOR))
        old_cookie = session_role_cookie_name(parent)
        player.cookies.set(old_cookie, ACTOR + "." + access.code_for(parent, ACTOR))
        page = player.get(_own(child) + "/case-history")
        assert LABEL not in page.text
        assert not any("coc_runner_session_role_" in line for line in page.headers.get_list("set-cookie"))
        assert player.get(_own(parent) + "/recap").status_code == 200
        assert LABEL in player.get(_own(child) + "/case-history").text


def test_player_gateway_keeps_the_archive_but_does_not_offer_another_session(
    cases: tuple[TestClient, str, str],
) -> None:
    keeper, parent, child = cases
    settings = keeper.app.state.settings
    host = "192.168.24.8"
    origin = f"https://{host}:8443"
    cfg = LanInvestigatorAccess(child, host, 8443)
    app = create_app(settings, investigator_guest=cfg)
    access = keeper.app.state.session_role_access
    with TestClient(app, base_url=origin, client=("192.168.24.15", 42000)) as guest:
        assert guest.get(cfg.join_path).status_code == 200
        assert guest.post(cfg.join_path, data={"code": access.code_for(child, ACTOR)},
                          headers={"origin": origin}, follow_redirects=False).status_code == 303
        result = guest.get(_own(child) + "/case-history")
        assert result.status_code == 200 and "离开低语中的旅店" in result.text
        assert LABEL not in result.text and PERSONAL[ACTOR] not in result.text
        assert guest.get(_own(parent) + "/recap").status_code == 403


def test_archive_only_resolves_links_in_its_current_results() -> None:
    history = [{"source_session_id": f"session-case-{i}", "campaign_sequence_number": i, "scenario_title": "测试案件"}
               for i in range(1, 22)]
    checked: list[str] = []

    def verify(source: str) -> str | None:
        checked.append(source)
        return None

    render_case_history_archive(history, base_href="/local", query="", page=2, personal_source_recap=verify)
    assert len(checked) == CASE_HISTORY_PAGE_SIZE
    assert checked == [f"session-case-{i}" for i in range(21 - CASE_HISTORY_PAGE_SIZE, 21 - 2 * CASE_HISTORY_PAGE_SIZE, -1)]
    checked.clear()
    render_case_history_archive(history, base_href="/local", query="不匹配", page=1, personal_source_recap=verify)
    assert checked == []
