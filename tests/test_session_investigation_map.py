from __future__ import annotations

from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
import re

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_investigation_map import investigation_map_href, render_investigation_map
from coc_runner.config import Settings
from coc_runner.domain.canonical_state import CanonicalVisibilityScope
from coc_runner.domain.investigation_map import build_investigation_map, map_node_id
from coc_runner.domain.models import DraftAction, ScenarioClue, ViewerRole
from coc_runner.domain.npc_conversation import NpcConversationRecord
from coc_runner.main import create_app
from tests.helpers import make_participant, make_scenario
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


SID = "session-investigation-map"
SECRET = "未公开地窖和失踪者真相"
PRIVATE = "只有林舟知道的证言"
TIME = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _join(client: TestClient, actor_id: str) -> None:
    path = f"/app/sessions/{SID}/join"
    assert client.get(path).status_code == 200
    code = client.app.state.session_role_access.code_for(SID, actor_id)
    assert client.post(path, data={"code": code}, headers={"origin": LOCAL_ORIGIN},
                       follow_redirects=False).status_code == 303


def _seed(client: TestClient) -> None:
    clues = [dict(clue_id="clue.paper", title="重编号的运单", text="两版日期不同。", status="discovered")]
    clues.extend(dict(clue_id=f"clue.p{i}", title=f"个人发现{i}", text=f"只给调查员{i}的内容",
                      status="private_to_actor", visibility_scope="investigator_private", visible_to=[f"investigator-{i}"])
                 for i in range(1, 5))
    clues.extend([
        dict(clue_id="clue.hidden", title=SECRET, text=SECRET, status="partially_understood", visibility_scope="kp_only"),
        dict(clue_id="clue.not-found", title="未找到的信", text=SECRET, status="undiscovered"),
    ])
    scenes = [
        dict(scene_id="scene.window", title="仓库接待窗", summary="登记台在铁窗后。", revealed=True,
             linked_clue_ids=[item["clue_id"] for item in clues], keeper_notes=[SECRET]),
        dict(scene_id="scene.side", title="林舟见过的装卸棚", summary="潮湿的退货标签。", revealed=True,
             known_to_actor_ids=["investigator-1"], linked_clue_ids=["clue.paper"]),
        dict(scene_id="scene.hidden", title=SECRET, summary=SECRET, visibility_scope="kp_only", revealed=False,
             linked_clue_ids=["clue.paper", "clue.hidden"]),
    ]
    scenario = make_scenario(clues=clues, scenes=scenes, start_scene_id="scene.window", npcs=[
        dict(npc_id="npc.clerk", name="沈禾", role="签收文员", keeper_notes=[SECRET]),
        dict(npc_id="npc.hidden", name="幕后人", role=SECRET, keeper_notes=[SECRET]),
    ])
    assert client.get("/app/setup").status_code == 200
    response = client.post("/sessions/start", json={
        "session_id": SID, "keeper_id": "keeper-1", "keeper_name": "主持人",
        "scenario": scenario,
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, 5)],
    }, headers={"origin": LOCAL_ORIGIN})
    assert response.status_code == 201, response.text
    service = client.app.state.session_service
    session = service.repository.get(SID)
    version = session.state_version
    runtime = session.canonical_state.npc_runtime["npc.clerk"]
    runtime.known_to_investigators = True
    runtime.visibility_scope = CanonicalVisibilityScope.PUBLIC
    runtime.present_in_scene = True
    runtime.active_scene_id = "scene.window"
    def record(key: str, text: str, listeners: list[str], reply: str | None = None) -> NpcConversationRecord:
        return NpcConversationRecord(
            record_id=key, npc_id="npc.clerk", npc_name="沈禾", kind="statement", text=text,
            source_session_id=SID, source_scene_id="scene.window", source_event_id="event-" + key,
            reply_to_record_id=reply, heard_by_actor_ids=listeners, created_at=TIME,
        )
    session.npc_conversations = [
        record("claim.public", "我只签收当天的编号。", [f"investigator-{i}" for i in range(1, 5)]),
        record("claim.private", PRIVATE, ["investigator-1"]),
        record("claim.reply", "我之前说的是另一本登记册。", ["investigator-1", "investigator-2"], "claim.private"),
        record("claim.hidden", SECRET, []),
    ]
    session.draft_actions.append(DraftAction(actor_id="keeper-1", actor_type="keeper", draft_text=SECRET,
                                            visibility_scope="public"))
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_map_fixture")


@pytest.fixture
def clients(tmp_path: Path):
    settings = Settings(db_url=f"sqlite:///{(tmp_path / 'map.sqlite').as_posix()}", local_llm_enabled=False)
    app = create_app(settings)
    with _network_client(app) as keeper:
        _seed(keeper)
        players = [_network_client(app) for _ in range(4)]
        stranger = _network_client(app)
        try:
            for i, client in enumerate(players, 1):
                _join(client, f"investigator-{i}")
            yield keeper, players, stranger
        finally:
            for client in [*players, stranger]:
                client.close()


class MapHTML(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.hrefs: list[str] = []
        self.tags: set[str] = set()
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.add(tag)
        data = dict(attrs)
        if data.get("id"):
            self.ids.add(data["id"])
        if data.get("href"):
            self.hrefs.append(data["href"])


@pytest.mark.parametrize("i", [1, 2, 3, 4])
def test_map_projects_four_separate_role_knowledge_sets_without_side_effects(clients, i: int) -> None:
    keeper, players, _ = clients
    service = keeper.app.state.session_service
    before = service.snapshot_session(SID)
    path = investigation_map_href(SID, f"investigator-{i}")
    response = players[i - 1].get(path + ".json")
    assert response.status_code == 200
    graph = response.json()
    assert graph["read_only"] is True and graph["language_preference"] == "zh-CN"
    assert graph["viewer_id"] == f"investigator-{i}" and graph["state_version"] == before["state_version"]
    titles = {node["title"] for node in graph["nodes"]}
    assert f"个人发现{i}" in titles and "重编号的运单" in titles
    assert all(f"个人发现{j}" not in titles for j in range(1, 5) if j != i)
    assert ("林舟见过的装卸棚" in titles) is (i == 1)
    ids = {node["node_id"] for node in graph["nodes"]}
    assert all(edge["source"] in ids and edge["target"] in ids for edge in graph["edges"])
    assert (map_node_id("conversation", "claim.private") in ids) is (i == 1)
    assert any(edge["relation"] == "reply" for edge in graph["edges"]) is (i == 1)
    for hidden in (SECRET, "未找到的信", "npc.hidden", "scene.hidden", "claim.hidden", "clue.hidden",
                   "private_notes", "hidden_flags", "raw_provider", "draft_actions", "keeper_notes"):
        assert hidden not in response.text
    if i != 1:
        assert PRIVATE not in response.text and map_node_id("conversation", "claim.private") not in response.text
    html = players[i - 1].get(path)
    assert html.status_code == 200 and "调查关系图" in html.text
    assert "仅整理你当前已获知的信息" in html.text and SECRET not in html.text
    assert response.headers["cache-control"] == "no-store" and response.headers["vary"] == "Cookie"
    assert html.headers["referrer-policy"] == "no-referrer"
    assert service.snapshot_session(SID) == before


def test_keeper_has_own_map_but_investigators_and_strangers_cannot_read_it(clients) -> None:
    keeper, players, stranger = clients
    path = investigation_map_href(SID)
    graph = keeper.get(path + ".json").json()
    assert SECRET in str(graph) and graph["viewer_role"] == "keeper"
    page = keeper.get(path)
    assert "主持人资料包含尚未公开的信息" in page.text and ">unknown<" not in page.text
    for suffix in ("", ".json"):
        assert stranger.get(path + suffix).status_code == 403
        for i, player in enumerate(players, 1):
            assert player.get(path + suffix).status_code == 403
            assert stranger.get(investigation_map_href(SID, f"investigator-{i}") + suffix).status_code == 403
            other = i % 4 + 1
            assert player.get(investigation_map_href(SID, f"investigator-{other}") + suffix).status_code == 403


def test_hidden_endpoint_and_new_hidden_facts_cannot_change_graph_or_search_results(clients) -> None:
    keeper, players, _ = clients
    path = investigation_map_href(SID, "investigator-2")
    before = players[1].get(path + ".json").json()
    assert map_node_id("scene", "scene.hidden") not in str(before)
    service = keeper.app.state.session_service
    session = service.repository.get(SID)
    version = session.state_version
    session.scenario.clues.append(ScenarioClue(clue_id="clue.secret-new", title="全新秘密", text=SECRET,
                                              status="discovered", visibility_scope="kp_only"))
    session.scenario.scenes[-1].linked_clue_ids.append("clue.secret-new")
    session.state_version += 1
    service.repository.save(session, expected_version=version, reason="synthetic_hidden_change")
    after = players[1].get(path + ".json").json()
    assert after.pop("state_version") == before.pop("state_version") + 1
    assert after == before
    assert "无命中" in players[1].get(path, params={"q": "全新秘密"}).text


def test_search_focus_and_svg_links_use_stable_visible_nodes_and_escape_text(clients) -> None:
    keeper, players, _ = clients
    service = keeper.app.state.session_service
    view = service.get_session_view(SID, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR)
    before = view.model_dump(mode="json")
    graph = build_investigation_map(view)
    assert view.model_dump(mode="json") == before
    assert graph == build_investigation_map(view)
    node = next(item for item in graph.nodes if item.kind == "clue")
    node.title = '<img src=x onerror="bad()">&证据'
    node.text = '</script><script>bad()</script>'
    path = investigation_map_href(SID, "investigator-1")
    html = render_investigation_map(graph, base_href=path, query="证据", focus=node.node_id)
    parsed = MapHTML(html)
    assert "svg" in parsed.tags and not {"script", "img", "iframe"} & parsed.tags
    assert "&lt;img" in html and "&lt;/script&gt;" in html
    assert node.node_id in parsed.ids and any(node.node_id in href for href in parsed.hrefs)
    assert all(href[1:] in parsed.ids for href in parsed.hrefs if href.startswith("#"))
    fresh = players[0].get(path, params={"q": "签收", "focus": map_node_id("conversation", "claim.public")})
    assert "找到" in fresh.text and "我只签收当天的编号" in fresh.text
    assert "回应旧记录" in fresh.text and "不证明因果或证言属实" in fresh.text
    assert "无命中" in players[0].get(path, params={"q": "不存在的公开线索"}).text
    stale = players[0].get(path, params={"focus": map_node_id("clue", "clue.hidden")})
    assert "所选节点不在当前可见资料" in stale.text and SECRET not in stale.text
    disconnected = graph.model_copy(update={"edges": []})
    assert "暂无可见的明确关联" in render_investigation_map(disconnected, base_href=path)


def test_historical_claim_and_remote_npc_do_not_get_invented_scene_relations(clients) -> None:
    keeper, _, _ = clients
    view = keeper.app.state.session_service.get_session_view(
        SID, viewer_id="investigator-1", viewer_role=ViewerRole.INVESTIGATOR,
    )
    record = view.visible_npc_conversations[0]
    record.source_session_id = "session-old"
    npc = next(npc for npc in view.canonical_projection.npcs if npc.npc_id == "npc.clerk")
    npc.present_in_scene = False
    npc.active_scene_id = None
    npc.last_seen_scene_title = "仓库接待窗"
    graph = build_investigation_map(view)
    assert any(node.from_previous_case for node in graph.nodes)
    assert not any(edge.relation == "npc_present" for edge in graph.edges)
    html = render_investigation_map(graph, base_href=investigation_map_href(SID, "investigator-1"))
    assert "不是本局新发生的对话" in html and "不代表当前位置" in html
    empty = graph.model_copy(update={"nodes": [], "edges": []})
    assert "尚无可绘制的资料" in render_investigation_map(empty, base_href="/map")


def test_map_edges_do_not_pass_through_unrelated_nodes_or_imply_extra_relations(clients) -> None:
    keeper, _, _ = clients
    graph = build_investigation_map(keeper.app.state.session_service.get_session_view(
        SID, viewer_id=None, viewer_role=ViewerRole.KEEPER,
    ))
    html = render_investigation_map(graph, base_href=investigation_map_href(SID))
    rectangles = [(int(x), int(y), int(width), int(height)) for x, y, width, height in re.findall(
        r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)"', html)]
    paths = re.findall(r'<path class="map-relation" d="([^"]+)"', html)
    assert len(paths) == len(graph.edges) and len(rectangles) == len(graph.nodes)
    for path in paths:
        points = [(int(x), int(y)) for x, y in re.findall(r'[ML] (\d+) (\d+)', path)]
        assert len(points) >= 4
        for (x1, y1), (x2, y2) in zip(points, points[1:]):
            assert x1 == x2 or y1 == y2
            for x, y, width, height in rectangles:
                if x1 == x2:
                    assert not (x < x1 < x + width and max(y1, y2) > y and min(y1, y2) < y + height)
                else:
                    assert not (y < y1 < y + height and max(x1, x2) > x and min(x1, x2) < x + width)
    assert 'marker-end="url(#map-edge-arrow)"' in html and 'stroke-dasharray="6 4"' in html


def test_map_entries_are_reachable_without_entering_debug_or_changing_role(clients) -> None:
    keeper, players, _ = clients
    assert investigation_map_href(SID) in MapHTML(keeper.get(f"/app/sessions/{SID}/keeper").text).hrefs
    for i, player in enumerate(players, 1):
        workspace = f"/app/sessions/{SID}/investigator/investigator-{i}"
        assert workspace + "/investigation-map" in MapHTML(player.get(workspace).text).hrefs


def test_missing_session_and_invalid_actor_fail_closed_without_traceback(clients) -> None:
    keeper, _, _ = clients
    assert keeper.get(investigation_map_href("session-missing")).status_code == 404
    response = keeper.get(investigation_map_href(SID, "someone-else") + ".json")
    assert response.status_code == 400 and SECRET not in response.text and "Traceback" not in response.text
