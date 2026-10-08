from __future__ import annotations

import re
from collections.abc import Iterator
from html import escape
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.models import SessionStatus, UpdateSessionLifecycleRequest
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.main import create_app
from tests.test_investigation_findings_continuity import _finding, _finish, _follow_up, _source
from tests.test_keeper_supervised_clue_discovery_resolution import KEEPER_ID
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def seed_long_campaign(client: TestClient, count: int = 13) -> str:
    sid = _source(client, 4)
    service = client.app.state.session_service
    for number in range(1, count + 1):
        if number > 1:
            service.update_keeper_session_lifecycle(sid, UpdateSessionLifecycleRequest(
                operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE,
                expected_state_version=service.snapshot_session(sid)["state_version"],
            ))
        label = "个人笔录" if number % 2 else "共同笔录"
        _finding(client, sid, private=bool(number % 2), narration=f"{label}{number:02d}：巡查副本仍待核对。")
        sid = _follow_up(client, sid, _finish(client, sid),
                         scenario=build_fog_harbor_bells_scenario().model_dump(mode="json"))
    return sid


@pytest.fixture(scope="module")
def campaign(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, str]]:
    path = tmp_path_factory.mktemp("case-history") / "campaign.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False))
    with TestClient(app) as client:
        sid = seed_long_campaign(client)
        service = app.state.session_service
        before = {entry.session_id: service.snapshot_session(entry.session_id)
                  for entry in service.list_sessions()}
        yield client, sid
        assert before == {key: service.snapshot_session(key) for key in before}


def _url(sid: str, actor: str = "investigator-1") -> str:
    return f"/app/sessions/{sid}/investigator/{actor}/case-history"


def _sequences(html: str) -> list[int]:
    return [int(number) for number in re.findall(r"<h4>第 (\d+) 场", html)]


def test_all_archived_cases_are_accessible_in_order(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    first = client.get(_url(sid))
    assert first.status_code == 200
    assert _sequences(first.text) == list(range(13, 5, -1))
    assert "第 1 / 2 页 · 13 场" in first.text
    second = client.get(_url(sid), params={"page": 2})
    assert _sequences(second.text) == [5, 4, 3, 2, 1]
    assert "个人笔录01" in second.text
    assert _sequences(client.get(_url(sid), params={"page": 999999}).text) == [5, 4, 3, 2, 1]


def test_workspace_and_recap_link_to_complete_history(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    for suffix in ("", "/recap"):
        page = client.get(f"/app/sessions/{sid}/investigator/investigator-1{suffix}")
        assert f'href="{_url(sid)}"' in page.text
        assert "查看全部往期案件（13 场）" in page.text
    keeper = client.get(f"/app/sessions/{sid}/keeper")
    assert f'/app/sessions/{sid}/keeper/case-history?actor_id=investigator-1' in keeper.text


@pytest.mark.parametrize("actor", ["investigator-1", "investigator-2", "investigator-3", "investigator-4"])
def test_search_uses_only_the_selected_investigators_knowledge(
    campaign: tuple[TestClient, str], actor: str,
) -> None:
    client, sid = campaign
    private = client.get(_url(sid, actor), params={"q": "个人笔录01"})
    assert private.status_code == 200
    assert _sequences(private.text) == ([1] if actor == "investigator-1" else [])
    if actor == "investigator-1":
        assert "个人笔录01：巡查副本仍待核对。" in private.text
    else:
        assert "没有找到匹配的往期案件" in private.text
    shared = client.get(_url(sid, actor), params={"q": "共同笔录02"})
    assert _sequences(shared.text) == [2]


def test_keeper_can_select_each_investigator_without_merging_histories(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    url = f"/app/sessions/{sid}/keeper/case-history"
    for actor, expected in (("investigator-1", [1]), ("investigator-2", [])):
        response = client.get(url, params={"actor_id": actor, "q": "个人笔录01", "page": 99})
        assert response.status_code == 200
        assert _sequences(response.text) == expected
        assert f'value="{actor}" selected' in response.text
    assert client.get(url, params={"actor_id": "not-a-participant"}).status_code == 400


def test_search_is_escaped_and_preserved_in_pagination(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    url = _url(sid)
    page = client.get(url, params={"q": "雾港钟声"})
    assert "q=%E9%9B%BE%E6%B8%AF%E9%92%9F%E5%A3%B0" in page.text
    assert _sequences(client.get(url, params={"q": "   ", "page": 1}).text) == list(range(13, 5, -1))
    query = '<script>alert("未命中")</script>'
    no_match = client.get(url, params={"q": query})
    assert no_match.status_code == 200 and "没有找到匹配的往期案件" in no_match.text
    assert escape(query, quote=True) in no_match.text and query not in no_match.text


@pytest.mark.parametrize("params", [{"page": 0}, {"page": -1}, {"page": 1000000}, {"q": "字" * 121}])
def test_invalid_archive_queries_fail_closed(campaign: tuple[TestClient, str], params: dict[str, Any]) -> None:
    client, sid = campaign
    assert client.get(_url(sid), params=params).status_code == 422


def test_read_only_headers_restart_and_unknown_identity(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    response = client.get(_url(sid), params={"page": 2})
    assert response.headers["cache-control"] == "no-store"
    assert "cookie" in response.headers["vary"].lower()
    assert response.headers["referrer-policy"] == "same-origin"
    assert client.post(_url(sid), data={"q": "anything"}).status_code == 405
    assert client.get(_url(sid, "unknown-actor")).status_code == 400
    assert client.get(_url("session-missing-history")).status_code == 404
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        page = restarted.get(_url(sid), params={"q": "个人笔录01"})
        assert _sequences(page.text) == [1]


def test_network_role_gate_protects_archive_and_counts(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    access = client.app.state.session_role_access
    assert access.is_protected(sid)
    with _network_client(client.app) as peer:
        assert peer.get(_url(sid)).status_code == 403
        peer.get(f"/app/sessions/{sid}/join")
        joined = peer.post(f"/app/sessions/{sid}/join", headers={"origin": LOCAL_ORIGIN},
                           data={"code": access.code_for(sid, "investigator-2")})
        assert joined.status_code == 200
        own = peer.get(_url(sid, "investigator-2"), params={"q": "个人笔录01", "actor_id": "investigator-1"})
        assert own.status_code == 200 and _sequences(own.text) == []
        assert "个人笔录01：巡查副本仍待核对。" not in own.text
        for url in (_url(sid), f"/app/sessions/{sid}/keeper/case-history"):
            blocked = peer.get(url, params={"q": "个人笔录01"})
            assert blocked.status_code == 403
            assert "个人笔录01：巡查副本仍待核对。" not in blocked.text


def test_full_archived_clue_text_is_searchable_and_readable() -> None:
    from coc_runner.api.web_case_memory import render_case_history_archive

    summary = "旧" * 450 + '<svg onload="not-executable">末尾核对关键词</svg>'
    memory = {"campaign_sequence_number": 1, "scenario_title": "长记录案件",
              "known_clues": [{"title": "归档线索", "summary": summary}],
              "public_epilogue": "已收束", "outcome": "resolved"}
    html = render_case_history_archive([memory], base_href="/local", query="末尾核对关键词", page=1)
    assert _sequences(html) == [1]
    assert escape(summary) in html and summary not in html
    assert "已解决" in html


def test_unrevealed_truth_is_not_part_of_archive_search(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    for url in (_url(sid), f"/app/sessions/{sid}/keeper/case-history"):
        response = client.get(url, params={"q": "仅供 Keeper 的未揭示真相"})
        assert response.status_code == 200 and _sequences(response.text) == []
        assert "第 1 / 1 页 · 0 场" in response.text


def test_empty_history_and_read_only_requests(client: TestClient) -> None:
    sid = _source(client, 1)
    service = client.app.state.session_service
    before = service.snapshot_session(sid)
    for url in (_url(sid), f"/app/sessions/{sid}/keeper/case-history"):
        response = client.get(url)
        assert response.status_code == 200
        assert "还没有往期案件记录" in response.text
        assert _sequences(response.text) == []
        assert response.headers["cache-control"] == "no-store"
    assert service.snapshot_session(sid) == before


def test_search_does_not_mutate_order_or_render_unrelated_fields() -> None:
    from copy import deepcopy
    from coc_runner.api.web_case_memory import render_case_history_archive

    history = [{"campaign_sequence_number": 1, "scenario_title": "Old PORT",
                "unrelated_keeper_text": "不应索引或显示的秘密"}]
    before = deepcopy(history)
    html = render_case_history_archive(history, base_href="/local", query="old port", page=1)
    assert _sequences(html) == [1]
    assert "不应索引或显示的秘密" not in html
    empty = render_case_history_archive(history, base_href="/local", query="不应索引", page=1)
    assert _sequences(empty) == []
    assert history == before


def test_page_boundaries_cover_the_supported_history_capacity() -> None:
    from coc_runner.api.web_case_memory import render_case_history_archive

    history = [{"campaign_sequence_number": index, "scenario_title": f"案件 {index}"} for index in range(1, 101)]
    numbers = []
    for page in range(1, 14):
        html = render_case_history_archive(history, base_href="/local", query="", page=page)
        numbers.extend(_sequences(html))
    assert numbers == list(range(100, 0, -1))
