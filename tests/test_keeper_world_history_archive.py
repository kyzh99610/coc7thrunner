from __future__ import annotations

import re
from copy import deepcopy
from collections.abc import Iterator
from html import escape
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.config import Settings
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.main import create_app
from tests.helpers import all_sessions
from tests.test_keeper_supervised_campaign_world_memory import (
    SECRET_LOCATION_NOTE, SECRET_NPC_NOTE, SECRET_THREAD,
    _follow_up, _resolve, _seed_resolved_world_state, _start_source,
)
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def seed_world_campaign(client: TestClient, count: int = 12) -> str:
    sid = _start_source(client, participant_count=4)
    for number in range(1, count + 1):
        _resolve(client, sid)
        source = _seed_resolved_world_state(client, sid)
        scenario = build_fog_harbor_bells_scenario().model_dump(mode="json")
        scenario["title"] = f"雾港后续{number:02d}"
        sid = _follow_up(client, source, scenario=scenario)["session_id"]
    return sid


@pytest.fixture(scope="module")
def campaign(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, str]]:
    path = tmp_path_factory.mktemp("world-history") / "campaign.sqlite"
    app = create_app(Settings(db_url=f"sqlite:///{path.as_posix()}", local_llm_enabled=False))
    with TestClient(app) as client:
        sid = seed_world_campaign(client)
        service = app.state.session_service
        before = {entry.session_id: service.snapshot_session(entry.session_id)
                  for entry in all_sessions(service)}
        yield client, sid
        assert before == {key: service.snapshot_session(key) for key in before}


def _url(sid: str) -> str:
    return f"/app/sessions/{sid}/keeper/world-history"


def _sequences(html: str) -> list[int]:
    return [int(number) for number in re.findall(r"<h4>第 (\d+) 场 ·", html.split('id="keeper-campaign-memory"')[0])]


def test_old_world_archives_are_reachable_from_keeper_workspace(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    preview = client.get(f"/app/sessions/{sid}/keeper")
    assert _sequences(preview.text) == [12, 11, 10, 9, 8]
    assert f'href="{_url(sid)}"' in preview.text
    assert "查找全部 12 场的记录" in preview.text
    first = client.get(_url(sid))
    assert first.status_code == 200
    assert _sequences(first.text) == [12, 11, 10, 9, 8]
    assert "<h2>12 场</h2>" in first.text and "第 1/3 页" in first.text
    assert _sequences(client.get(_url(sid), params={"page": 2}).text) == [7, 6, 5, 4, 3]
    assert _sequences(client.get(_url(sid), params={"page": 3}).text) == [2, 1]
    assert _sequences(client.get(_url(sid), params={"page": 999999}).text) == [2, 1]


@pytest.mark.parametrize("query", ["阿岚", "潮线旅店公共厅", SECRET_NPC_NOTE, SECRET_LOCATION_NOTE, SECRET_THREAD])
def test_search_includes_archived_npcs_locations_and_threads(
    campaign: tuple[TestClient, str], query: str,
) -> None:
    client, sid = campaign
    page = client.get(_url(sid), params={"q": query})
    assert page.status_code == 200
    assert "<h2>找到 12 场</h2>" in page.text and "第 1/3 页" in page.text
    assert len(_sequences(page.text)) == 5
    assert SECRET_NPC_NOTE in page.text


def test_unique_old_case_and_no_match_search(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    assert _sequences(client.get(_url(sid), params={"q": "雾港后续01"}).text) == [2]
    empty = client.get(_url(sid), params={"q": "从未归档的人物"})
    assert _sequences(empty.text) == []
    assert "没有找到。换个人物、地点或备注试试。" in empty.text
    assert "<h2>找到 0 场</h2>" in empty.text


@pytest.mark.parametrize("actor", ["investigator-1", "investigator-2", "investigator-3", "investigator-4"])
def test_all_player_roles_are_denied_world_history_and_search_counts(
    campaign: tuple[TestClient, str], actor: str,
) -> None:
    client, sid = campaign
    access = client.app.state.session_role_access
    with _network_client(client.app) as peer:
        assert peer.get(_url(sid), params={"q": SECRET_NPC_NOTE}).status_code == 403
        peer.get(f"/app/sessions/{sid}/join")
        assert peer.post(f"/app/sessions/{sid}/join", headers={"origin": LOCAL_ORIGIN},
                         data={"code": access.code_for(sid, actor)}).status_code == 200
        denied = peer.get(_url(sid), params={"q": SECRET_NPC_NOTE, "viewer_role": "keeper"})
        assert denied.status_code == 403
        assert SECRET_NPC_NOTE not in denied.text
        assert "12 场" not in denied.text
        own = peer.get(f"/app/sessions/{sid}/investigator/{actor}/case-history", params={"q": "阿岚受何船长威胁"})
        assert SECRET_NPC_NOTE not in own.text
        for suffix in (f"/investigator/{actor}", f"/investigator/{actor}/recap"):
            public = peer.get(f"/app/sessions/{sid}{suffix}")
            assert public.status_code == 200
            assert _url(sid) not in public.text
            assert not any(secret in public.text for secret in (SECRET_NPC_NOTE, SECRET_LOCATION_NOTE, SECRET_THREAD))
        assert peer.get(f"/app/sessions/{sid}/recap").status_code == 403


def test_keeper_role_can_read_without_mutating_and_restart_preserves_history(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    access = client.app.state.session_role_access
    with _network_client(client.app) as keeper:
        keeper.get(f"/app/sessions/{sid}/join")
        assert keeper.post(f"/app/sessions/{sid}/join", headers={"origin": LOCAL_ORIGIN},
                           data={"code": access.code_for(sid, "keeper")}).status_code == 200
        result = keeper.get(_url(sid), params={"page": 3})
        assert result.status_code == 200 and _sequences(result.text) == [2, 1]
        assert result.headers["cache-control"] == "no-store"
        assert "cookie" in result.headers["vary"].lower()
        assert result.headers["referrer-policy"] == "same-origin"
        assert keeper.post(_url(sid), headers={"origin": LOCAL_ORIGIN}).status_code == 405
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _sequences(restarted.get(_url(sid), params={"q": "雾港后续01"}).text) == [2]


@pytest.mark.parametrize("params", [{"page": 0}, {"page": 1000000}, {"q": "x" * 121}])
def test_invalid_search_bounds(campaign: tuple[TestClient, str], params: dict) -> None:
    client, sid = campaign
    assert client.get(_url(sid), params=params).status_code == 422


def test_empty_and_missing_history(client: TestClient) -> None:
    sid = _start_source(client)
    before = client.app.state.session_service.snapshot_session(sid)
    empty = client.get(_url(sid))
    assert empty.status_code == 200
    missing = client.get(_url("session-world-history-missing"))
    assert missing.status_code == 404 and missing.headers["cache-control"] == "no-store"
    assert client.app.state.session_service.snapshot_session(sid) == before


def test_search_paging_retains_query_and_escapes_user_input(campaign: tuple[TestClient, str]) -> None:
    client, sid = campaign
    result = client.get(_url(sid), params={"q": "  阿岚  ", "page": 2})
    assert _sequences(result.text) == [7, 6, 5, 4, 3]
    for number in (1, 3):
        href = _url(sid) + "?" + urlencode({"q": "阿岚", "page": number})
        assert escape(href, quote=True) + "#world-history-results" in result.text
    malicious = '<script>alert("world")</script>'
    result = client.get(_url(sid), params={"q": malicious})
    assert malicious not in result.text
    assert f'value="{escape(malicious, quote=True)}"' in result.text
    assert "<h2>找到 0 场</h2>" in result.text


def test_full_notes_are_escaped_searchable_and_unrelated_data_is_not_indexed() -> None:
    from coc_runner.api.web_world_memory import render_world_history_archive

    note = "旧" * 500 + '<img src="x" onerror="not-executable">末尾备注关键词'
    memory = {"campaign_sequence_number": 1, "scenario_title": "Old HARBOR",
              "npc_memories": [{"name": "证人", "keeper_notes": [note],
                                "keeper_npc_definition": {"secret": "不应索引的完整人物定义"}}],
              "location_memories": [{"title": "旧码头", "runtime_notes": ["地图留痕"]}],
              "unresolved_threads": [{"text": "尚未核对", "source_beat_title": "最后证言"}],
              "raw_provider_body": "不应读取的原始响应"}
    before = deepcopy(memory)
    for query in ("  old  harbor ", "末尾备注关键词", "地图留痕", "最后证言"):
        page = render_world_history_archive([memory], base_href="/local", query=query, page=1)
        assert _sequences(page) == [1]
        assert escape(note) in page
        assert '<img src="x"' not in page
        assert "不应索引的完整人物定义" not in page
        assert "不应读取的原始响应" not in page
    for query in ("不应索引的完整人物定义", "不应读取的原始响应"):
        page = render_world_history_archive([memory], base_href="/local", query=query, page=1)
        assert _sequences(page) == []
    assert memory == before


def test_entire_supported_archive_capacity_is_accessible() -> None:
    from coc_runner.api.web_world_memory import render_world_history_archive

    history = [{"campaign_sequence_number": number, "scenario_title": f"案件{number}"}
               for number in range(1, 101)]
    before = deepcopy(history)
    visited = []
    for number in range(1, 21):
        html = render_world_history_archive(history, base_href="/local", query="", page=number)
        assert f"第 {number}/20 页" in html and "<h2>100 场</h2>" in html
        visited.extend(_sequences(html))
    assert visited == list(range(100, 0, -1))
    assert history == before
