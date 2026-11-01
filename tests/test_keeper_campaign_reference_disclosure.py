from __future__ import annotations

from copy import deepcopy
from html.parser import HTMLParser
from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.routes.web_app import _render_keeper_campaign_reference
from tests.helpers import make_participant
from tests.test_investigation_findings_continuity import _finding, _finish, _follow_up, _source
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client
from tests.test_keeper_supervised_campaign_thread_continuation import (
    KEEPER_ID, SOURCE_ID, PUBLIC_OBJECTIVE_ID, PUBLIC_NOTE, _activate,
    _continuation_scenario, _follow_up as _world_follow_up, _start_seeded_source,
)


class Disclosures(HTMLParser):
    def __init__(self, html: str) -> None:
        super().__init__()
        self.details: list[dict[str, str | None]] = []
        self.stack: list[dict[str, str | None]] = []
        self.forms: list[tuple[str, list[str | None]]] = []
        self.feed(html)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "details":
            self.details.append(values)
            self.stack.append(values)
        elif tag == "form":
            self.forms.append((str(values.get("action") or ""), [p.get("id") for p in self.stack]))

    def handle_endtag(self, tag: str) -> None:
        if tag == "details":
            self.stack.pop()


def _snapshot(players: int) -> dict[str, Any]:
    return {
        "session_id": "session-current", "keeper_id": "keeper-1",
        "participants": [make_participant(f"investigator-{i}", f"调查员{i}") for i in range(1, players + 1)],
        "character_states": {
            f"investigator-{i}": {"case_memory_history": [{
                "campaign_sequence_number": 1, "source_session_id": "session-prior",
                "scenario_title": "上一个案件", "public_epilogue": "已确认的公开尾声。",
                "known_clues": [{"title": f"个人记录{i}", "summary": f"只有调查员{i}当时知道的证言。"}],
            }]}
            for i in range(1, players + 1)
        },
    }


@pytest.mark.parametrize("players", [1, 2, 3, 4])
def test_campaign_reference_and_each_investigator_start_closed(players: int) -> None:
    snapshot = _snapshot(players)
    before = deepcopy(snapshot)
    html = _render_keeper_campaign_reference(snapshot)
    parsed = Disclosures(html)
    outer = next(d for d in parsed.details if d.get("id") == "keeper-tools-campaign-history")
    assert "open" not in outer and "data-keeper-tool" in outer
    people = [d for d in parsed.details if "keeper-case-memory-actor" in str(d.get("class"))]
    assert len(people) == players and all("open" not in p for p in people)
    assert "前案与跨场交接" in html and "按调查员核对" in html
    for i in range(1, players + 1):
        assert f"调查员{i} 的案件记忆" in html
        assert f"只有调查员{i}当时知道的证言。" in html
        assert f"/keeper/case-history?actor_id=investigator-{i}" in html
    assert 'href="/app/sessions/session-prior/recap"' in html
    assert parsed.forms == [] and snapshot == before


def test_new_campaign_does_not_gain_an_empty_history_group() -> None:
    snapshot = _snapshot(4)
    snapshot["character_states"] = {actor: {} for actor in snapshot["character_states"]}
    assert _render_keeper_campaign_reference(snapshot) == ""


def test_archived_names_and_memory_are_still_escaped() -> None:
    snapshot = _snapshot(1)
    snapshot["participants"][0]["display_name"] = '<img src="x" onerror="bad()">'
    snapshot["character_states"]["investigator-1"]["case_memory_history"][0]["public_epilogue"] = "<script>bad()</script>"
    html = _render_keeper_campaign_reference(snapshot)
    assert "<img" not in html and "<script>" not in html
    assert "&lt;img" in html and "&lt;script&gt;bad()&lt;/script&gt;" in html


def test_cross_case_feedback_expands_only_the_reference_group() -> None:
    parsed = Disclosures(_render_keeper_campaign_reference(_snapshot(4), expanded=True))
    outer = next(d for d in parsed.details if d.get("id") == "keeper-tools-campaign-history")
    assert "open" in outer
    assert all("open" not in d for d in parsed.details if "keeper-case-memory-actor" in str(d.get("class")))


@pytest.mark.parametrize("leaf", [
    "npcs/npc.fog_harbor.alan/recall", "npcs/npc.fog_harbor.alan/state", "campaign-threads/continue",
])
def test_failed_cross_case_forms_remain_expanded_without_mutation(client: TestClient, leaf: str) -> None:
    child = _world_follow_up(client, _start_seeded_source(client), scenario=_continuation_scenario("disclosure-error"))
    active = _activate(client, child)
    service = client.app.state.session_service
    before = service.snapshot_session(child["session_id"])
    response = client.post(f"/app/sessions/{child['session_id']}/keeper/{leaf}", data={
        "operator_id": KEEPER_ID, "expected_state_version": str(active["state_version"]),
        "source_session_id": SOURCE_ID, "campaign_memory_source_session_id": SOURCE_ID,
    })
    assert response.status_code == 400, response.text
    outer = next(d for d in Disclosures(response.text).details if d.get("id") == "keeper-tools-campaign-history")
    assert "open" in outer
    assert service.snapshot_session(child["session_id"]) == before
    normal = client.get(f"/app/sessions/{child['session_id']}/keeper")
    outer = next(d for d in Disclosures(normal.text).details if d.get("id") == "keeper-tools-campaign-history")
    assert "open" not in outer


def test_confirmed_thread_feedback_stays_visible_without_a_second_write(client: TestClient) -> None:
    child = _world_follow_up(client, _start_seeded_source(client), scenario=_continuation_scenario("disclosure-success"))
    active = _activate(client, child)
    response = client.post(f"/app/sessions/{child['session_id']}/keeper/campaign-threads/continue", data={
        "operator_id": KEEPER_ID, "expected_state_version": str(active["state_version"]),
        "source_session_id": SOURCE_ID, "source_objective_id": PUBLIC_OBJECTIVE_ID,
        "public_note": PUBLIC_NOTE, "continuation_confirmed": "true",
    })
    assert response.status_code == 200
    outer = next(d for d in Disclosures(response.text).details if d.get("id") == "keeper-tools-campaign-history")
    assert "open" in outer and "本案正在追踪" in response.text
    saved = client.app.state.session_service.snapshot_session(child["session_id"])
    assert saved["state_version"] == active["state_version"] + 1
    assert client.get(f"/app/sessions/{child['session_id']}/keeper").status_code == 200
    assert client.app.state.session_service.snapshot_session(child["session_id"]) == saved


def test_live_follow_up_keeps_current_controls_outside_history_and_views_scoped(client: TestClient) -> None:
    sid = _source(client, 4)
    _finding(client, sid, private=True, narration="仅调查员一获知的前案证言。")
    child = _follow_up(client, sid, _finish(client, sid))
    service = client.app.state.session_service
    before = {s.session_id: service.snapshot_session(s.session_id) for s in service.list_sessions()}
    with _network_client(client.app) as keeper:
        keeper.get("/app/sessions")
        assert keeper.post("/app/join", data={"code": client.app.state.session_role_access.code_for(child, "keeper")},
                           headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
        for _ in range(2):
            page = keeper.get(f"/app/sessions/{child}/keeper")
            assert page.status_code == 200
            parsed = Disclosures(page.text)
            outer = next(d for d in parsed.details if d.get("id") == "keeper-tools-campaign-history")
            assert "open" not in outer
            current_forms = [(action, parents) for action, parents in parsed.forms
                             if action.endswith(("/keeper/narration", "/keeper/lifecycle"))]
            assert current_forms and all("keeper-tools-campaign-history" not in parents for _, parents in current_forms)
            assert "仅调查员一获知的前案证言。" in page.text
            assert page.headers["cache-control"] == "no-store"
    for i in range(1, 5):
        with _network_client(client.app) as player:
            player.get("/app/sessions")
            assert player.post("/app/join", data={"code": client.app.state.session_role_access.code_for(child, f"investigator-{i}")},
                               headers={"origin": LOCAL_ORIGIN}, follow_redirects=False).status_code == 303
            assert player.get(f"/app/sessions/{child}/keeper").status_code == 403
            page = player.get(f"/app/sessions/{child}/investigator/investigator-{i}")
            assert page.status_code == 200
            assert ("仅调查员一获知的前案证言。" in page.text) == (i == 1)
            assert "keeper-tools-campaign-history" not in page.text
            assert "仅供 Keeper 的未揭示真相" not in page.text
    assert before == {key: service.snapshot_session(key) for key in before}
