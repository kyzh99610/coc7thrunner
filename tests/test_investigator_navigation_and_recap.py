from __future__ import annotations

from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.local_web_trust import session_role_cookie_name
from coc_runner.config import Settings
from coc_runner.domain.models import DraftAction, SessionEvent, SessionStatus
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _copy_cookies, _network_client


SESSION_ID = "session-investigator-reading"
SECRET = "主持人未公开的地下仪式"
UNAPPROVED = "未批准模型草稿不能作为历史"


class Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def _links(html: str) -> list[str]:
    parser = Links()
    parser.feed(html)
    return parser.hrefs


def _join(client: TestClient, actor: str, session_id: str = SESSION_ID) -> None:
    url = f"/app/sessions/{session_id}/join"
    assert client.get(url).status_code == 200
    response = client.post(url, data={"code": client.app.state.session_role_access.code_for(session_id, actor)},
                           headers={"origin": LOCAL_ORIGIN}, follow_redirects=False)
    assert response.status_code == 303


def _seed(keeper: TestClient) -> None:
    clues = [dict(title=f"公开线索{i}", text=f"第{i}条证据的完整原文。" * 20,
                  status="discovered", visibility_scope="public") for i in range(9)]
    clues += [dict(title=f"调查员{i}专属证据", text=f"只能告知调查员{i}的证据内容",
                   status="private_to_actor", visibility_scope="investigator_private",
                   visible_to=[f"investigator-{i}"]) for i in range(1, 5)]
    clues += [dict(title=SECRET, text=SECRET, status="discovered", visibility_scope="kp_only"),
              dict(title="未发现的公开证据", text=SECRET, status="undiscovered", visibility_scope="public")]
    assert keeper.get("/app/setup").status_code == 200
    created = keeper.post("/sessions/start", json={
        "session_id": SESSION_ID, "keeper_name": "测试主持人",
        "scenario": make_scenario(clues=clues),
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, 5)],
    }, headers={"origin": LOCAL_ORIGIN})
    assert created.status_code == 201, created.text
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    time = datetime(2026, 1, 1, tzinfo=timezone.utc)
    session.timeline.extend(SessionEvent(event_type="manual_action", text=f"公开历史{i:02}", created_at=time + timedelta(minutes=i))
                            for i in range(45))
    session.timeline.append(SessionEvent(event_type="manual_action", text=SECRET, visibility_scope="kp_only"))
    for i in range(1, 5):
        session.timeline.append(SessionEvent(
            event_type="manual_action", text=f"专属历史{i}",
            visibility_scope="investigator_private", visible_to=[f"investigator-{i}"],
            structured_payload={"never_render": SECRET},
        ))
    session.timeline.append(SessionEvent(event_type="manual_action", text=UNAPPROVED, is_authoritative=False))
    session.draft_actions.append(DraftAction(
        actor_id=session.keeper_id, actor_type="keeper", visibility_scope="public", draft_text=UNAPPROVED,
    ))
    session.state_version += 1
    service.repository.save(session, reason="test_seed_investigator_reading", expected_version=version)


@pytest.fixture
def role_clients(tmp_path: Path):
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'navigation.sqlite').as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as keeper:
        _seed(keeper)
        players = [_network_client(app) for _ in range(4)]
        stranger = _network_client(app)
        try:
            for i, player in enumerate(players, 1):
                _join(player, f"investigator-{i}")
            yield keeper, players, stranger, settings
        finally:
            for client in [*players, stranger]:
                client.close()


@pytest.mark.parametrize("index", range(4))
def test_each_joined_player_has_safe_navigation_and_resumable_session(role_clients, index: int) -> None:
    keeper, players, _, _ = role_clients
    player = players[index]
    actor = f"investigator-{index + 1}"
    workspace = f"/app/sessions/{SESSION_ID}/investigator/{actor}"
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    for path in ("/app/sessions", workspace, workspace + "/recap"):
        page = player.get(path)
        assert page.status_code == 200
        assert page.headers["cache-control"] == "no-store"
        assert SECRET not in page.text
        hrefs = _links(page.text)
        assert workspace in hrefs or workspace + "/recap" in hrefs
        assert not any("/keeper" in href or "/access" in href or "/knowledge" in href or "/app/setup" in href for href in hrefs)
        assert not any(f"/investigator/investigator-{i}" in href for href in hrefs for i in range(1, 5) if i != index + 1)
        for href in dict.fromkeys(hrefs):
            if href.startswith("/"):
                assert player.get(href).status_code == 200, href
    assert "我加入的会话" in player.get("/app/sessions").text
    assert "查看开场准备" in player.get("/app/sessions").text
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("index", range(4))
def test_recap_has_complete_known_clues_and_scoped_history_without_drafts(role_clients, index: int) -> None:
    _, players, _, _ = role_clients
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-{index + 1}/recap"
    player = players[index]
    pages = [player.get(recap, params={"page": page}) for page in range(1, 4)]
    assert all(page.status_code == 200 for page in pages)
    combined = "".join(page.text for page in pages)
    assert all(f"公开历史{i:02}" in combined for i in range(45))
    assert all(f"公开线索{i}" in pages[0].text for i in range(9))
    assert ("第8条证据的完整原文。" * 20) in pages[0].text
    for i in range(1, 5):
        assert (f"专属历史{i}" in combined) is (i == index + 1)
        assert (f"调查员{i}专属证据" in combined) is (i == index + 1)
        assert f"调查员{i} 的私人笔记" not in combined
    assert SECRET not in combined and UNAPPROVED not in combined
    assert "未发现的公开证据" not in combined
    assert "第 1 / 3 页" in pages[0].text and "较早的记录" in pages[0].text
    assert "第 3 / 3 页" in pages[2].text and "较新的记录" in pages[2].text
    assert all(page.text.count('<form method="get"') == 2 for page in pages)
    assert all('aria-label="搜索我的已知线索"' in page.text for page in pages)
    assert all('<button class="button-button" type="submit">查找记录</button>' in page.text for page in pages)
    assert '<form method="post"' not in combined
    assert "行动声明和骰点是已记录的尝试，不等同成功" in combined


def test_unjoined_or_forged_roles_cannot_discover_sessions_or_read_recap(role_clients) -> None:
    keeper, _, stranger, _ = role_clients
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    for cookie in ("", "investigator-1." + "0" * 64, "keeper." + "0" * 64,
                   "outsider." + keeper.app.state.session_role_access.code_for(SESSION_ID, "outsider")):
        stranger.cookies.clear()
        if cookie:
            stranger.cookies.set(session_role_cookie_name(SESSION_ID, namespace=keeper.app.state.local_cookie_namespace), cookie)
        index = stranger.get("/app/sessions")
        assert index.status_code == 200 and SESSION_ID not in index.text
        assert SECRET not in index.text
        assert stranger.get(recap).status_code == 403
    assert "地下" not in stranger.get(recap).text


@pytest.mark.parametrize("suffix", ["", "/keeper", "/recap", "/access", "/keeper/module", "/investigator/investigator-2/recap"])
def test_old_keeper_endpoints_stay_forbidden_even_with_query_impersonation(role_clients, suffix: str) -> None:
    keeper, players, _, _ = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    response = players[0].get(f"/app/sessions/{SESSION_ID}{suffix}", params={"viewer_role": "keeper", "viewer_id": "investigator-2"})
    assert response.status_code == 403
    assert SECRET not in response.text
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("page", ["0", "-1", "NaN", "1000000"])
def test_invalid_page_is_rejected_without_writes(role_clients, page: str) -> None:
    keeper, players, _, _ = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    assert players[0].get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap", params={"page": page}).status_code == 422
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


def test_page_clamps_to_last_visible_page_and_does_not_count_hidden_records(role_clients) -> None:
    _, players, _, _ = role_clients
    page = players[0].get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap?page=999999")
    assert page.status_code == 200
    assert "第 3 / 3 页 · 47 条" in page.text


def test_restart_keeps_joined_session_and_recap_without_new_snapshots(role_clients) -> None:
    keeper, players, _, settings = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    restarted = create_app(settings)
    with _network_client(restarted) as returning:
        _copy_cookies(players[0], returning)
        assert SESSION_ID in returning.get("/app/sessions").text
        page = returning.get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap")
        assert page.status_code == 200 and "专属历史1" in page.text
        assert "专属历史2" not in page.text and SECRET not in page.text
        assert restarted.state.session_service.snapshot_session(SESSION_ID) == before


def test_mixed_keeper_and_player_access_uses_distinct_cards_not_raw_player_session(role_clients) -> None:
    keeper, players, _, _ = role_clients
    player = players[0]
    assert keeper.post("/sessions/start", json={
        "session_id": "session-other-keeper", "keeper_name": "其他主持人",
        "scenario": make_scenario(), "participants": [make_participant("investigator-1", "另团调查员")],
    }, headers={"origin": LOCAL_ORIGIN}).status_code == 201
    _join(player, "keeper", "session-other-keeper")
    listing = player.get("/app/sessions")
    assert "我加入的会话" in listing.text
    assert f"/app/sessions/{SESSION_ID}/keeper" not in listing.text
    assert "/app/sessions/session-other-keeper/keeper" in listing.text
    assert SECRET not in listing.text


def test_html_payloads_escape_without_rendering_metadata_or_enabling_provider(role_clients, monkeypatch) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    payload = '<script>alert("x")</script><img src="https://external.invalid/x">'
    session.timeline.append(SessionEvent(event_type="manual_action", text=payload, structured_payload={"secret": SECRET}))
    session.scenario.clues[0].text = payload
    session.state_version += 1
    service.repository.save(session, reason="test_escape_reading", expected_version=version)
    def forbidden(*args, **kwargs):
        raise AssertionError("recap must not build a keeper view or call a model")
    monkeypatch.setattr(service, "get_keeper_workspace", forbidden)
    monkeypatch.setattr(service, "snapshot_session", forbidden)
    monkeypatch.setattr(keeper.app.state.local_llm_service, "generate_assistant", forbidden)
    response = players[0].get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap")
    assert response.status_code == 200 and "&lt;script&gt;" in response.text
    assert payload not in response.text and "<img" not in response.text and SECRET not in response.text
    assert "<script src=" not in response.text
    assert "我的调查回顾" in players[0].get("/app/sessions").text


@pytest.mark.parametrize("status", ["planned", "active", "paused", "completed"])
def test_all_lifecycle_states_have_only_accessible_player_recap_links(role_clients, status: str) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    session.status = SessionStatus(status)
    session.state_version += 1
    service.repository.save(session, reason="test_reading_lifecycle", expected_version=version)
    page = players[0].get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1")
    assert page.status_code == 200
    assert f"/app/sessions/{SESSION_ID}/recap" not in _links(page.text)
    for href in _links(page.text):
        if href.startswith("/") and "/playtest/" not in href:
            assert players[0].get(href).status_code == 200, href


def _history(html: str) -> str:
    return html.split('<section id="investigator-recap-history"', 1)[1].split('</section>', 1)[0]


def _clues(html: str) -> str:
    return html.split('<section id="investigator-recap-clues"', 1)[1].split("</section>", 1)[0]


@pytest.mark.parametrize("index", range(4))
def test_current_clue_search_only_counts_owned_or_public_material(role_clients, index: int) -> None:
    keeper, players, _, _ = role_clients
    player = players[index]
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-{index + 1}/recap"
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    exact = player.get(recap, params={"clue_q": "  第8条证据的完整原文  "})
    section = _clues(exact.text)
    assert exact.status_code == 200 and "找到 1 条线索" in section
    assert '<details class="list-card" open><summary>公开线索8' in section
    assert "第8条证据的完整原文。" * 20 in section and "公开线索7" not in section
    own = player.get(recap, params={"clue_q": f"只能告知调查员{index + 1}的证据内容"})
    assert f"<summary>调查员{index + 1}专属证据" in _clues(own.text)
    for term in (SECRET, "未发现的公开证据", "没有这条线索",
                 *(f"调查员{j}专属证据" for j in range(1, 5) if j != index + 1)):
        other = player.get(recap, params={"clue_q": term})
        assert other.status_code == 200
        section = _clues(other.text)
        assert "找到 0 条线索" in section and "<details" not in section
        assert "没有匹配的已知线索" in section and detail_not_rendered(other.text, term)
        assert other.headers["cache-control"] == "no-store"
    assert service.snapshot_session(SESSION_ID) == before


def detail_not_rendered(html: str, term: str) -> bool:
    # Reflected search values are user input, not a disclosed result.
    return all(f">{term}<" not in area for area in (_clues(html), _history(html)))


def test_clue_and_history_search_keep_each_others_filters_and_clear_independently(role_clients) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    page = players[0].get(recap, params={"q": "公开历史", "clue_q": "完整原文", "page": "2"})
    clues, history = _clues(page.text), _history(page.text)
    assert "找到 9 条线索" in clues and "第 2 / 3 页 · 45 条匹配记录" in history
    assert 'name="q" value="公开历史"' in clues and 'name="page" value="2"' in clues
    assert 'name="clue_q" value="完整原文"' in history
    forward = next(link for link in _links(history) if parse_qs(urlsplit(link).query).get("page") == ["3"])
    assert parse_qs(urlsplit(forward).query) == {"q": ["公开历史"], "page": ["3"], "clue_q": ["完整原文"]}
    clear_clue, = _links(clues)
    assert parse_qs(urlsplit(clear_clue).query) == {"q": ["公开历史"], "page": ["2"]}
    clear_history = next(link for link in _links(history) if not parse_qs(urlsplit(link).query).get("page"))
    both = players[0].get(clear_history)
    assert "找到 9 条线索" in _clues(both.text) and "第 1 / 3 页 · 47 条" in _history(both.text)
    assert service.snapshot_session(SESSION_ID) == before


def test_clue_search_does_not_build_keeper_data_and_renders_queries_literally(role_clients, monkeypatch) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    query = 'Café + A&B <img src="https://external.invalid/x">'
    session.scenario.clues[0].text = query + "\nB2"
    session.state_version += 1
    service.repository.save(session, reason="test_clue_body_search", expected_version=version)

    def forbidden(*args, **kwargs):
        raise AssertionError("clue search cannot inspect private keeper data or send prompts")

    monkeypatch.setattr(service, "get_keeper_workspace", forbidden)
    monkeypatch.setattr(keeper.app.state.local_llm_service, "generate_assistant", forbidden)
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    found = players[0].get(recap, params={"clue_q": query.casefold()})
    assert found.status_code == 200
    assert "找到 1 条线索" in _clues(found.text)
    assert "Café + A&amp;B &lt;img" in _clues(found.text) and "\nB2" in _clues(found.text)
    assert '<img src="https://external.invalid/x">' not in found.text
    assert players[0].get(recap, params={"clue_q": "a" * 121}).status_code == 422


def test_search_finds_older_history_across_all_pages_and_keeps_query_when_paging(role_clients) -> None:
    keeper, players, _, _ = role_clients
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    exact = players[0].get(recap, params={"q": "  公开历史00  ", "page": 999999})
    assert exact.status_code == 200
    assert "第 1 / 1 页 · 1 条匹配记录" in exact.text
    assert _history(exact.text).count('<article') == 1
    assert "公开历史00</p>" in exact.text
    assert 'value="公开历史00"' in exact.text
    assert "清空历史搜索" in exact.text
    page = players[0].get(recap, params={"q": "公开历史"})
    seen: list[str] = []
    for index in range(3):
        history = _history(page.text)
        assert f"第 {index + 1} / 3 页 · 45 条匹配记录" in history
        seen.extend(f"公开历史{i:02}" for i in range(45) if f"公开历史{i:02}</p>" in history)
        links = [link for link in _links(history) if "?" in link]
        assert all(parse_qs(urlsplit(link).query).get("q") == ["公开历史"] for link in links)
        if index < 2:
            next_page = next(link for link in links if parse_qs(urlsplit(link).query)["page"] == [str(index + 2)])
            page = players[0].get(next_page)
            assert page.status_code == 200
    assert len(seen) == len(set(seen)) == 45
    clear = next(link for link in _links(history) if link.endswith("/recap#investigator-recap-history"))
    assert "第 1 / 3 页 · 47 条" in players[0].get(clear).text
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("index", range(4))
def test_search_only_counts_current_roles_visible_authoritative_text(role_clients, index: int) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-{index + 1}/recap"
    own = players[index].get(recap, params={"q": f"专属历史{index + 1}"})
    assert own.status_code == 200 and "1 条匹配记录" in own.text
    assert _history(own.text).count('<article') == 1
    for query in (SECRET, UNAPPROVED, "never_render", "私人笔记", "不存在的发言",
                  *(f"专属历史{i}" for i in range(1, 5) if i != index + 1)):
        response = players[index].get(recap, params={"q": query, "page": 99})
        assert response.status_code == 200
        history = _history(response.text)
        assert "第 1 / 1 页 · 0 条匹配记录" in history
        assert '<article' not in history
        assert "没有找到匹配的可见记录" in history
        assert response.headers["cache-control"] == "no-store"
    assert service.snapshot_session(SESSION_ID) == before


def test_search_is_literal_case_insensitive_escaped_and_links_preserve_special_characters(role_clients) -> None:
    keeper, players, _, _ = role_clients
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    query = 'Café + A&B? "证词" <img src="https://external.invalid/x">'
    session.timeline.extend(SessionEvent(event_type="manual_action", text=f"{query} · 证词编号{i}") for i in range(21))
    session.state_version += 1
    service.repository.save(session, reason="test_search_safe_literal", expected_version=version)
    before = service.snapshot_session(SESSION_ID)
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    response = players[0].get(recap, params={"q": query.upper()})
    assert response.status_code == 200
    history = _history(response.text)
    assert "第 1 / 2 页 · 21 条匹配记录" in history
    assert '<img' not in history and '&lt;IMG' in history and '&amp;B' in history
    older = next(link for link in _links(history) if parse_qs(urlsplit(link).query).get("page") == ["2"])
    assert parse_qs(urlsplit(older).query)["q"] == [query.upper()]
    last = players[0].get(older)
    assert last.status_code == 200 and _history(last.text).count('<article') == 1
    literal = players[0].get(recap, params={"q": ".*"})
    assert "0 条匹配记录" in literal.text
    assert service.snapshot_session(SESSION_ID) == before


def test_search_remains_scoped_read_only_after_restart_and_does_not_call_models(role_clients, monkeypatch) -> None:
    keeper, players, _, settings = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    restarted = create_app(settings)
    def forbidden(*args, **kwargs):
        raise AssertionError("history search must not access Keeper projection, write a snapshot, or call a model")
    with _network_client(restarted) as returning:
        monkeypatch.setattr(restarted.state.session_service, "get_keeper_workspace", forbidden)
        monkeypatch.setattr(restarted.state.session_service.repository, "save", forbidden)
        monkeypatch.setattr(restarted.state.local_llm_service, "generate_assistant", forbidden)
        _copy_cookies(players[0], returning)
        response = returning.get(f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap", params={"q": "专属历史1"})
        assert response.status_code == 200 and "1 条匹配记录" in response.text
        assert SECRET not in response.text and UNAPPROVED not in response.text
        assert "专属历史2" not in response.text
    assert service.snapshot_session(SESSION_ID) == before


def test_search_validation_and_role_impersonation_fail_without_writes(role_clients) -> None:
    keeper, players, stranger, _ = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    recap = f"/app/sessions/{SESSION_ID}/investigator/investigator-1/recap"
    assert players[0].get(recap, params={"q": "字" * 121}).status_code == 422
    assert players[0].get(recap, params={"q": "字" * 120}).status_code == 200
    assert stranger.get(recap, params={"q": SECRET}).status_code == 403
    forged = players[0].get(recap.replace("investigator-1", "investigator-2"), params={"q": "专属历史2", "viewer_id": "investigator-1"})
    assert forged.status_code == 403
    assert service.snapshot_session(SESSION_ID) == before
