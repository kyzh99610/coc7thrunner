from __future__ import annotations

from urllib.parse import parse_qs, urlsplit

import pytest

from coc_runner.domain.models import (
    DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, SessionEvent, SessionStatus,
)
from coc_runner.domain.session_record import session_history_category
from coc_runner.main import create_app
from tests.test_investigator_navigation_and_recap import (
    SESSION_ID, SECRET, UNAPPROVED, _links, role_clients,
)
from tests.test_web_session_role_access import _copy_cookies, _network_client


PATH = f"/app/sessions/{SESSION_ID}/keeper/history"
METADATA = "HISTORY_METADATA_CANARY"


def _results(html: str) -> str:
    return html.split('id="keeper-history-results"', 1)[1].split('</section>', 1)[0]


def _append(keeper, events: list[SessionEvent]) -> None:
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    session.timeline.extend(events)
    session.state_version += 1
    service.repository.save(session, reason="test_keeper_history", expected_version=version)


def test_keeper_can_read_every_record_not_only_recent_eight_and_reads_do_not_write(role_clients) -> None:
    keeper, _, _, _ = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    pages = [keeper.get(PATH, params={"page": page}) for page in (1, 2, 3)]
    assert all(page.status_code == 200 for page in pages)
    results = "".join(_results(page.text) for page in pages)
    assert results.count('<article') == 51
    assert all(f"公开历史{i:02}</p>" in results for i in range(45))
    assert SECRET in results and all(f"专属历史{i}" in results for i in range(1, 5))
    assert "仅 Keeper" in results
    assert "指定可见：调查员1（Keeper 可见）" in results
    assert UNAPPROVED not in results
    assert "未审草稿" in pages[0].text and "声明只代表尝试" in pages[0].text
    assert "不要直接投屏或转发" in pages[0].text
    assert "第 3 / 3 页 · 51 条记录" in keeper.get(PATH, params={"page": 999999}).text
    for page in pages:
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["vary"] == "Cookie"
        assert page.headers["referrer-policy"] == "no-referrer"
        assert page.text.count('<form method="get"') == 1
        assert '<form method="post"' not in page.text
    assert service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("index", range(4))
def test_investigators_and_strangers_cannot_read_keeper_records_or_spoof_role(role_clients, index: int) -> None:
    keeper, players, stranger, _ = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    for client in (players[index], stranger):
        response = client.get(PATH, params={"q": "专属历史", "viewer_role": "keeper", "viewer_id": "keeper"})
        assert response.status_code == 403
        assert SECRET not in response.text and "专属历史" not in response.text
    recap = players[index].get(f"/app/sessions/{SESSION_ID}/investigator/investigator-{index + 1}/recap")
    assert PATH not in _links(recap.text) and SECRET not in recap.text
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


def test_public_and_restricted_filters_follow_existing_visibility_policy_without_internal_data(role_clients) -> None:
    keeper, _, _, _ = role_clients
    _append(keeper, [
        SessionEvent(event_type="manual_action", text="小组证词：两人听见第二次钟声。",
                     visibility_scope="shared_clue", visible_to=["investigator-1", "investigator-2"],
                     structured_payload={"private_payload": METADATA}),
        SessionEvent(event_type="manual_action", text=METADATA, visibility_scope="system_internal"),
    ])
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    public = keeper.get(PATH, params={"scope": "public"})
    restricted = keeper.get(PATH, params={"scope": "restricted"})
    assert "46 条匹配记录" in public.text
    assert "专属历史" not in _results(public.text) and SECRET not in public.text
    assert "6 条匹配记录" in restricted.text
    assert SECRET in restricted.text and "指定可见：调查员1、调查员2（Keeper 可见）" in restricted.text
    assert METADATA not in public.text + restricted.text
    for query in (METADATA, "private_payload", UNAPPROVED, "私人笔记"):
        page = keeper.get(PATH, params={"q": query})
        assert "0 条匹配记录" in page.text and '<article' not in _results(page.text)
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


def test_search_finds_old_text_and_keeps_every_filter_through_pagination(role_clients) -> None:
    keeper, _, _, _ = role_clients
    query = 'Café + A&B? "证词" <img src="https://external.invalid/x">'
    _append(keeper, [SessionEvent(
        event_type="player_action", actor_id="investigator-1", text=f"{query} · 记录{i:02}",
        visibility_scope="shared_clue", visible_to=["investigator-1", "investigator-2"],
        structured_payload={"type": DETERMINISTIC_RULE_CHECK_RECEIPT_ACTION_TYPE, "never_render": METADATA},
    ) for i in range(21)])
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    filters = {"q": query.upper(), "actor_id": "investigator-1", "kind": "rule", "scope": "restricted"}
    first = keeper.get(PATH, params=filters)
    assert first.status_code == 200 and "第 1 / 2 页 · 21 条匹配记录" in first.text
    assert _results(first.text).count('<article') == 20
    assert '<img' not in first.text and '&lt;IMG' in first.text
    assert "规则结果 · 调查员1" in first.text
    assert METADATA not in first.text
    older = next(link for link in _links(_results(first.text)) if parse_qs(urlsplit(link).query).get("page") == ["2"])
    assert parse_qs(urlsplit(older).query) == {**{key: [value] for key, value in filters.items()}, "page": ["2"]}
    last = keeper.get(older)
    assert last.status_code == 200 and _results(last.text).count('<article') == 1
    assert "记录00</p>" in last.text
    exact = keeper.get(PATH, params={"q": "  公开历史00  ", "page": 99})
    assert "第 1 / 1 页 · 1 条匹配记录" in exact.text and "公开历史00</p>" in exact.text
    assert 'value="公开历史00"' in exact.text
    literal = keeper.get(PATH, params={"q": ".*"})
    assert "0 条匹配记录" in literal.text
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("event_type,kind,label", [
    ("player_action", "declaration", "玩家声明"),
    ("reviewed_action", "result", "正式结果"),
    ("manual_action", "result", "正式结果"),
])
def test_type_and_author_filters_distinguish_attempts_from_results(role_clients, event_type: str, kind: str, label: str) -> None:
    keeper, _, _, _ = role_clients
    _append(keeper, [SessionEvent(event_type=event_type, actor_id="investigator-2", text="这是一条指定记录者的正文。")])
    page = keeper.get(PATH, params={"actor_id": "investigator-2", "kind": kind})
    assert page.status_code == 200 and "1 条匹配记录" in page.text
    assert f"{label} · 调查员2" in _results(page.text)
    assert _results(page.text).count('<article') == 1


@pytest.mark.parametrize("params", [
    {"kind": "draft"}, {"scope": "kp_only"}, {"page": "0"}, {"page": "NaN"},
    {"page": "1000000"}, {"q": "字" * 121}, {"actor_id": "x" * 121},
])
def test_malformed_filters_fail_without_writes(role_clients, params: dict[str, str]) -> None:
    keeper, _, _, _ = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    assert keeper.get(PATH, params=params).status_code == 422
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


def test_unknown_author_has_clear_recovery_link_without_matching_other_records(role_clients) -> None:
    keeper, _, _, _ = role_clients
    before = keeper.app.state.session_service.snapshot_session(SESSION_ID)
    response = keeper.get(PATH, params={"actor_id": "not-a-member"})
    assert response.status_code == 400 and "所选记录者不在当前人物列表" in response.text
    assert response.headers["referrer-policy"] == "no-referrer"
    assert PATH in _links(response.text)
    assert SECRET not in response.text and "公开历史" not in response.text
    assert keeper.get(PATH).status_code == 200
    assert keeper.app.state.session_service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("status", list(SessionStatus))
def test_history_is_readable_across_lifecycle_and_keeper_entry_points_link_to_it(role_clients, status: SessionStatus) -> None:
    keeper, _, _, _ = role_clients
    service = keeper.app.state.session_service
    session = service.repository.get(SESSION_ID)
    version = session.state_version
    session.status = status
    session.state_version += 1
    service.repository.save(session, reason="test_history_lifecycle", expected_version=version)
    before = service.snapshot_session(SESSION_ID)
    for url in (f"/app/sessions/{SESSION_ID}/keeper", f"/app/sessions/{SESSION_ID}/recap"):
        response = keeper.get(url)
        assert response.status_code == 200 and PATH in _links(response.text)
    recap = keeper.get(f"/app/sessions/{SESSION_ID}/recap").text
    public_region = recap.split('id="session-public-recap"', 1)[1].split('</section>', 1)[0]
    assert SECRET not in public_region and "专属历史" not in public_region
    assert keeper.get(PATH, params={"q": "公开历史00"}).status_code == 200
    assert service.snapshot_session(SESSION_ID) == before


def test_restart_search_remains_readonly_and_never_builds_prompts_or_calls_models(role_clients, monkeypatch) -> None:
    keeper, players, _, settings = role_clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SESSION_ID)
    with _network_client(create_app(settings)) as restarted:
        def forbidden(*args: object, **kwargs: object) -> None:
            raise AssertionError("history must not write or generate anything")
        monkeypatch.setattr(restarted.app.state.session_service.repository, "save", forbidden)
        monkeypatch.setattr(restarted.app.state.session_service, "build_keeper_context_pack_from_workspace", forbidden)
        monkeypatch.setattr(restarted.app.state.local_llm_service, "generate_assistant", forbidden)
        _copy_cookies(keeper, restarted)
        response = restarted.get(PATH, params={"q": "公开历史00"})
        assert response.status_code == 200 and "1 条匹配记录" in response.text
        restarted.cookies.clear()
        _copy_cookies(players[0], restarted)
        assert restarted.get(PATH).status_code == 403
    assert service.snapshot_session(SESSION_ID) == before


@pytest.mark.parametrize("event_type,authoritative,expected", [
    ("player_action", True, "玩家声明"), ("manual_action", True, "正式结果"),
    ("reviewed_action", True, "正式结果"), ("session_started", True, "开场"),
    ("manual_action", False, None), ("import", True, None), ("rollback", True, None),
])
def test_record_classification_is_shared_with_export_and_excludes_nonfinal_content(
    event_type: str, authoritative: bool, expected: str | None,
) -> None:
    assert session_history_category(SessionEvent(event_type=event_type, text="记录", is_authoritative=authoritative)) == expected
