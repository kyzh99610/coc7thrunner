from __future__ import annotations

from dataclasses import replace
from html.parser import HTMLParser
from itertools import permutations
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_session_directory import (
    CAMPAIGN_HISTORY_PAGE_SIZE, DirectoryEntry, group_visible_campaigns, render_campaign_directory,
)
from coc_runner.api.routes.web_app import _render_session_card
from coc_runner.domain.models import ScenarioScene, SceneState, SessionStatus, UpdateSessionLifecycleRequest, VisibilityScope
from coc_runner.main import create_app
from tests.test_investigator_navigation_and_recap import _join, _links
from tests.test_keeper_supervised_follow_up_session import (
    KEEPER_ID, _create_source, _follow_up_payload, _resolve_source,
)
from tests.test_web_session_role_access import _copy_cookies, _network_client


ROOT = DirectoryEntry("session-source", "第一案", "completed", "2026-10-19T10:00:00+00:00")
CHILD = DirectoryEntry("session-second", "第二案", "active", "2026-10-19T11:00:00+00:00", ROOT.session_id, 2)
THIRD = DirectoryEntry("session-third", "第三案", "planned", "2026-10-19T12:00:00+00:00", CHILD.session_id, 3)


@pytest.mark.parametrize("entries", list(permutations([ROOT, CHILD, THIRD])))
def test_explicit_continuity_groups_independent_of_repository_order(entries: tuple[DirectoryEntry, ...]) -> None:
    groups = group_visible_campaigns(entries)
    assert len(groups) == 1
    assert groups[0].entries == (ROOT, CHILD, THIRD)
    assert groups[0].ongoing == (CHILD, THIRD)
    assert groups[0].completed == (ROOT,)


def test_same_title_or_newer_historical_save_never_changes_campaign_identity() -> None:
    unrelated = replace(ROOT, session_id="session-unrelated", updated_at="2026-10-20T20:00:00+00:00")
    groups = group_visible_campaigns([unrelated, CHILD, ROOT])
    assert [group.entries for group in groups] == [(ROOT, CHILD), (unrelated,)]


def test_missing_parent_wrong_sequence_and_cycles_do_not_merge_or_loop() -> None:
    wrong_sequence = replace(CHILD, sequence_number=5)
    missing_parent = replace(THIRD, previous_session_id="session-never-authorized")
    assert len(group_visible_campaigns([ROOT, wrong_sequence, missing_parent])) == 3
    cycle = replace(ROOT, previous_session_id=CHILD.session_id)
    assert group_visible_campaigns([cycle, CHILD])[0].entries == (cycle, CHILD)
    assert group_visible_campaigns([]) == ()


class DirectoryMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.group_count = 0
        self.history_attrs: list[dict[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if "campaign-directory-group" in (attributes.get("class") or "").split():
            self.group_count += 1
        if tag == "details" and attributes.get("class") == "campaign-history":
            self.history_attrs.append(attributes)


def _render(entries: list[DirectoryEntry]) -> str:
    return render_campaign_directory(
        entries, {entry.session_id: f"<p>{entry.session_id}</p>" for entry in entries},
        heading="我的团", description="选择案件", section_id="my-campaigns",
    )


def test_branching_ongoing_cases_are_all_selectable_and_history_collapsed() -> None:
    branch = replace(CHILD, session_id="session-branch", title="平行续案", status="paused")
    html = _render([ROOT, branch, CHILD])
    assert "本团有多个未结束案件，请选择" in html
    assert html.index(CHILD.session_id) < html.index(branch.session_id) < html.index(ROOT.session_id)
    for entry in (ROOT, branch, CHILD):
        assert html.count(entry.session_id) == 1
    parser = DirectoryMarkup()
    parser.feed(html)
    assert parser.group_count == 1
    assert len(parser.history_attrs) == 1 and "open" not in parser.history_attrs[0]


def test_all_completed_and_unjoined_predecessor_are_not_presented_as_continue_targets() -> None:
    html = _render([ROOT, replace(CHILD, status="completed")])
    assert "当前可见案件均已结束" in html and "往期案件（2）" in html
    html = _render([CHILD])
    assert "第 2 案" in html
    assert ROOT.session_id not in html and ROOT.title not in html
    assert "第二案 · 团档案" in html


def test_directory_title_is_escaped_without_remote_assets_or_forms() -> None:
    html = _render([replace(ROOT, title='<img src="https://invalid.example/secret">')])
    assert "&lt;img" in html and '<img' not in html
    assert "<script" not in html and "<form" not in html


def _past_cases(prefix: str, count: int) -> list[DirectoryEntry]:
    return [
        DirectoryEntry(f"{prefix}-{n}", f"{prefix} 调查 {n}", "completed", "2026-10-19T10:00:00+00:00",
                       f"{prefix}-{n - 1}" if n > 1 else "", n)
        for n in range(1, count + 1)
    ]


def test_long_history_paginates_without_rendering_hidden_cards_or_hiding_current_case() -> None:
    history = _past_cases("session-paged-keeper", 138)
    current = replace(history[-1], session_id="session-resume-current", previous_session_id=history[-1].session_id,
                      status="paused", sequence_number=139)
    visited: list[str] = []

    def render_card(sid: str) -> str:
        visited.append(sid)
        return f'<p class="rendered">{sid}</p>'

    options = dict(heading="团档案", description="长团", section_id="my-keeper-campaigns")
    first = render_campaign_directory([*history, current], render_card, **options)
    assert visited == [current.session_id, *(entry.session_id for entry in reversed(history[-CAMPAIGN_HISTORY_PAGE_SIZE:]))]
    assert "第 1 / 12 页" in first and "往期案件（138）" in first
    assert f'<p class="rendered">{history[0].session_id}</p>' not in first
    assert "最早一页" in first and "较早一页" in first
    earliest = next(href for href in _links(first) if parse_qs(urlsplit(href).query).get("history_page") == ["12"])
    query = parse_qs(urlsplit(earliest).query)
    assert query["history_section"] == ["my-keeper-campaigns"]
    assert query["history_group"] == [history[0].session_id]
    assert urlsplit(earliest).fragment.endswith(history[0].session_id)

    visited.clear()
    oldest = render_campaign_directory([*history, current], render_card, **options,
                                       history_section=query["history_section"][0], history_group=query["history_group"][0],
                                       history_page=500)
    assert visited == [current.session_id, *(entry.session_id for entry in reversed(history[:6]))]
    assert "第 12 / 12 页" in oldest and "较早一页" not in oldest and "最新一页" in oldest
    parser = DirectoryMarkup()
    parser.feed(oldest)
    assert len(parser.history_attrs) == 1 and "open" in parser.history_attrs[0]


def test_history_navigation_affects_only_the_selected_visible_group_and_section() -> None:
    owning = _past_cases("session-own", 17)
    other = _past_cases("session-other", 14)
    cases = owning + other
    cards = {entry.session_id: f'<p class="rendered">{entry.session_id}</p>' for entry in cases}
    options = dict(heading="我的团", description="长团", section_id="my-investigator-sessions")
    target = dict(history_section="my-investigator-sessions", history_group=owning[0].session_id, history_page=2)
    selected = render_campaign_directory(cases, cards, **options, **target)
    assert cards[owning[0].session_id] in selected and cards[owning[-1].session_id] not in selected
    assert cards[other[0].session_id] not in selected and cards[other[-1].session_id] in selected
    assert selected.count("第 2 / 2 页") == 1 and selected.count("第 1 / 2 页") == 1
    for unauthorized in (target | {"history_section": "my-keeper-campaigns"}, target | {"history_group": "unknown-marker"}):
        page = render_campaign_directory(cases, cards, **options, **unauthorized)
        assert cards[owning[0].session_id] not in page and "unknown-marker" not in page
        assert page.count("第 1 / 2 页") == 2


@pytest.fixture
def continued_campaign(client: TestClient) -> tuple[str, str]:
    source_id = _create_source(client, include_ai=False)
    source = _resolve_source(client, source_id)
    created = client.post(f"/sessions/{source_id}/keeper/follow-up", json=_follow_up_payload(source))
    assert created.status_code == 201, created.text
    child_id = created.json()["session_id"]
    return source_id, child_id


def test_keeper_sees_one_campaign_with_current_case_before_history_without_writes(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    source_id, child_id = continued_campaign
    service = client.app.state.session_service
    before = [service.snapshot_session(session_id) for session_id in continued_campaign]
    page = client.get("/app/sessions")
    assert page.status_code == 200
    html = page.text
    assert "我主持的团" in html and "准备开场 · Keeper" in html
    assert html.index(f'/app/sessions/{child_id}/keeper') < html.index(f'/app/sessions/{source_id}/keeper')
    assert "第 2 案" in html and "第 1 案 · 已结束" in html
    assert html.count(f'href="/app/sessions/{child_id}/keeper"') == 1
    assert html.count(f'href="/app/sessions/{source_id}/keeper"') == 1
    parser = DirectoryMarkup()
    parser.feed(html)
    assert parser.group_count == 1 and len(parser.history_attrs) == 1
    assert [service.snapshot_session(session_id) for session_id in continued_campaign] == before


def test_session_card_counts_only_unfinished_prompts_and_objectives(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    session = client.app.state.session_service.snapshot_session(continued_campaign[0])
    session["progress_state"]["queued_kp_prompts"] = [
        {"status": value} for value in ("pending", "acknowledged", "completed", "dismissed")
    ]
    session["progress_state"]["active_scene_objectives"] = [
        {"resolved": True}, {"resolved": False},
    ]
    assert "待处理提示 / 未完成目标：2 / 1" in _render_session_card(session)


@pytest.mark.parametrize("actor", ["investigator-1", "investigator-2"])
def test_player_campaign_directory_requires_separate_child_authorization(
    client: TestClient, continued_campaign: tuple[str, str], actor: str,
) -> None:
    source_id, child_id = continued_campaign
    service = client.app.state.session_service
    before = [service.snapshot_session(session_id) for session_id in continued_campaign]
    with _network_client(client.app) as player:
        _join(player, actor, source_id)
        html = player.get("/app/sessions").text
        assert "我加入的会话" in html and "查看本局记录" in html
        assert "继续我的调查" not in html
        assert child_id not in html and "雨夜档案馆" not in html
        assert player.get(f"/app/sessions/{child_id}/investigator/{actor}").status_code == 403
        _join(player, actor, child_id)
        html = player.get("/app/sessions").text
        assert "查看开场准备" in html and "往期案件（1）" in html
        parser = DirectoryMarkup()
        parser.feed(html)
        assert parser.group_count == 1
        hrefs = _links(html)
        assert f"/app/sessions/{child_id}/investigator/{actor}" in hrefs
        assert not any("/keeper" in href or "/app/setup" in href for href in hrefs)
        other = "investigator-2" if actor == "investigator-1" else "investigator-1"
        assert not any(f"/investigator/{other}" in href for href in hrefs)
        assert "下一场仍需保留人物卡伤势与资源" not in html
    assert [service.snapshot_session(session_id) for session_id in continued_campaign] == before


def test_child_only_access_does_not_reveal_predecessor_title_or_links(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    source_id, child_id = continued_campaign
    with _network_client(client.app) as player, _network_client(client.app) as stranger:
        _join(player, "investigator-1", child_id)
        page = player.get("/app/sessions")
        assert page.headers["cache-control"] == "no-store"
        assert "第 2 案" in page.text and "雨夜档案馆" in page.text
        assert "雾港钟声" not in page.text and source_id not in page.text
        assert source_id not in stranger.get("/app/sessions").text
        assert child_id not in stranger.get("/app/sessions").text
        forged = player.get("/app/sessions", params={
            "history_group": source_id, "history_section": "my-keeper-campaigns", "history_page": 9,
        })
        assert forged.status_code == 200
        assert source_id not in forged.text and "雾港钟声" not in forged.text


def test_mixed_roles_in_same_campaign_never_grant_parent_keeper_access(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    source_id, child_id = continued_campaign
    with _network_client(client.app) as returning:
        _join(returning, "investigator-1", source_id)
        _join(returning, "keeper", child_id)
        page = returning.get("/app/sessions")
        hrefs = _links(page.text)
        assert f"/app/sessions/{child_id}/keeper" in hrefs
        assert f"/app/sessions/{source_id}/investigator/investigator-1" in hrefs
        assert f"/app/sessions/{source_id}/keeper" not in hrefs
        assert returning.get(f"/app/sessions/{source_id}/keeper").status_code == 403


def test_session_absent_in_protected_listing_is_still_checked_at_read_time(
    client: TestClient, continued_campaign: tuple[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    access = client.app.state.session_role_access
    assert set(continued_campaign).issubset(access.protected_session_ids())
    monkeypatch.setattr(access, "protected_session_ids", lambda: [])
    with _network_client(client.app) as stranger:
        response = stranger.get("/app/sessions")
        assert response.status_code == 200
        assert all(session_id not in response.text for session_id in continued_campaign)
        assert "/app/setup" not in _links(response.text)


def test_completed_investigator_directory_does_not_build_workspace_or_lookup_followups(
    client: TestClient, continued_campaign: tuple[str, str], monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_id, child_id = continued_campaign
    service = client.app.state.session_service
    with _network_client(client.app) as player:
        _join(player, "investigator-1", source_id)
        _join(player, "investigator-1", child_id)

        def not_a_directory_read(*_args, **_kwargs):
            raise AssertionError("A directory card needs only that role's current location and case summary")

        monkeypatch.setattr(service, "_build_session_view", not_a_directory_read)
        monkeypatch.setattr(service, "list_follow_up_sessions", not_a_directory_read)
        response = player.get("/app/sessions")
        assert response.status_code == 200
        assert "往期案件（1）" in response.text and "查看开场准备" in response.text
        assert f"/app/sessions/{child_id}/investigator/investigator-1" in _links(response.text)


def test_investigator_directory_reuses_scoped_scene_title_projection(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    _, child_id = continued_campaign
    service = client.app.state.session_service
    child = service.repository.get(child_id)
    hidden = ScenarioScene(title="巡查队未公开的灯房", summary="只有主持人知道这间灯房的用途。",
                           visibility_scope=VisibilityScope.KP_ONLY)
    child.scenario.scenes.append(hidden)
    child.current_scene = SceneState(scene_id=hidden.scene_id, title=hidden.title, summary=hidden.summary)
    child.investigator_scenes = {}
    before = child.state_version
    child.state_version += 1
    service.repository.save(child, expected_version=before, reason="synthetic_hidden_scene")
    with _network_client(client.app) as player, _network_client(client.app) as keeper:
        _join(player, "investigator-1", child_id)
        _join(keeper, "keeper", child_id)
        view = service.get_investigator_workspace(child_id, viewer_id="investigator-1")[1]
        assert view.current_scene.title == "当前地点"
        page = player.get("/app/sessions")
        assert "当前场景：当前地点" in page.text
        assert hidden.title not in page.text and hidden.summary not in page.text and hidden.scene_id not in page.text
        assert hidden.title in keeper.get("/app/sessions").text


def test_returning_players_keep_same_directory_after_server_restart(
    client: TestClient, continued_campaign: tuple[str, str],
) -> None:
    source_id, child_id = continued_campaign
    service = client.app.state.session_service
    with _network_client(client.app) as player:
        _join(player, "investigator-1", source_id)
        _join(player, "investigator-1", child_id)
        before = [service.snapshot_session(session_id) for session_id in continued_campaign]
        app = create_app(client.app.state.settings)
        with _network_client(app) as returning:
            _copy_cookies(player, returning)
            page = returning.get("/app/sessions")
            assert "往期案件（1）" in page.text
            assert "第 2 案" in page.text and "查看开场准备" in page.text
            assert returning.get(f"/app/sessions/{child_id}/investigator/investigator-1").status_code == 200
            assert [app.state.session_service.snapshot_session(session_id) for session_id in continued_campaign] == before


@pytest.mark.parametrize("status,label", [
    (SessionStatus.ACTIVE, "继续我的调查"), (SessionStatus.PAUSED, "返回休息中的调查"),
])
def test_current_case_resumes_existing_lifecycle_without_implicitly_changing_it(
    client: TestClient, continued_campaign: tuple[str, str], status: SessionStatus, label: str,
) -> None:
    _, child_id = continued_campaign
    service = client.app.state.session_service
    child = service.snapshot_session(child_id)
    service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
        operator_id=KEEPER_ID, target_status=SessionStatus.ACTIVE,
        expected_state_version=child["state_version"],
    ))
    if status == SessionStatus.PAUSED:
        child = service.snapshot_session(child_id)
        service.update_keeper_session_lifecycle(child_id, UpdateSessionLifecycleRequest(
            operator_id=KEEPER_ID, target_status=status,
            expected_state_version=child["state_version"],
        ))
    with _network_client(client.app) as player:
        _join(player, "investigator-1", child_id)
        before = service.snapshot_session(child_id)
        assert label in player.get("/app/sessions").text
        assert player.get(f"/app/sessions/{child_id}/investigator/investigator-1").status_code == 200
        assert service.snapshot_session(child_id) == before
