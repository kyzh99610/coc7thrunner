from __future__ import annotations

from html import escape
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_handouts import delivered_pages, investigator_inserts, page_offers
from coc_runner.main import create_app
from tests.test_authored_clue_handouts import HANDOUT
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_fog_harbor_multi_investigator_round import _submit
from tests.test_fog_harbor_opening_routes import _resolve, _source
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_original_scenario_authoring import create, draft_payload, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


FIRST = "铅笔字仍可辨认。\n<潮位>在尺下。"
LAST = "墨迹已晕开。\n只剩一个蓝圈。"
TITLE = "水尺背面的夹纸"
A, B, C, D = (f"investigator-{i}" for i in range(1, 5))


def manuscript(*, timed: bool = True) -> ScenarioAuthoringDraft:
    data = draft_payload()
    base = data["clues"][0]
    page = {"title": TITLE, "text": FIRST, "requires_clue": 2}
    if timed:
        page.update({"revised_from": {"day": 2, "time": "00:00"}, "revised_text": LAST})
    data["clues"] = [base | {"player_handout": HANDOUT, "handout_insert": page},
                     base | {"key": 2, "title": "水尺校验单"}]
    return ScenarioAuthoringDraft.model_validate(data)


def start(client: TestClient, *, timed: bool = True) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=4) | draft_form_values(manuscript(timed=timed)))
    activate(client, sid)
    return sid


def give(client: TestClient, sid: str, index: int, actors: tuple[str, ...] = (A, B, C)) -> None:
    _submit(client, sid, actors[0], "请给我们看完整的资料，我想核对上面的时间。")
    current = state(client, sid)
    clue_id = current.scenario.clues[index].clue_id
    result = client.post(f"/app/sessions/{sid}/keeper/clues/{clue_id}/discovery-resolution", data={
        "outcome": "shared_with_selected_investigators", "operator_id": current.keeper_id,
        "expected_state_version": current.state_version, "source_player_action_id": _source(client, sid, actors[0]),
        "no_check_required_confirmed": "true", "resolution_confirmed": "true",
        "no_check_reason": "值班员主动请大家过目。", "result_narration": "你们看到了柜台留下的凭证。",
        **{f"discovery_recipient__{role}": "true" for role in actors},
    }, follow_redirects=False)
    assert result.status_code == 303 and "demo_error" not in result.headers["location"]


def form(current: SessionState, *actors: str, edition: str = "original") -> dict[str, str]:
    return {"operator_id": current.keeper_id, "expected_state_version": str(current.state_version),
            "edition": edition, "confirmed": "true", **{f"reader__{a}": "true" for a in actors}}


def endpoint(current: SessionState) -> str:
    return f"/app/sessions/{current.session_id}/keeper/clues/{current.scenario.clues[0].clue_id}/handout"


def send(client: TestClient, current: SessionState, *actors: str, edition: str = "original") -> Response:
    return client.post(endpoint(current), data=form(current, *actors, edition=edition), follow_redirects=False)


def test_deliveries_are_personal_across_midnight_restart_and_rollback(client: TestClient) -> None:
    sid = start(client)
    give(client, sid, 0)
    give(client, sid, 1)
    unclocked = state(client, sid)
    keeper = f"/app/sessions/{sid}/keeper"
    assert "请先确认游戏时钟" in client.get(keeper).text
    assert send(client, unclocked, A).status_code == 400
    assert clock(client, sid).status_code == 201
    ready = state(client, sid)
    html = client.get(keeper).text
    assert endpoint(ready) in html and escape(FIRST) in html and LAST not in html
    sent = send(client, ready, A)
    assert sent.status_code == 303 and "handout-delivered" in sent.headers["location"]
    first = state(client, sid)
    assert send(client, ready, B).status_code == 409
    assert send(client, first, A, B).status_code == 400
    _advance(client, sid, minutes=29)
    stale = state(client, sid)
    assert page_offers(stale)[ready.scenario.clues[0].clue_id].revised is False
    _advance(client, sid, minutes=1)
    midnight = state(client, sid)
    assert send(client, stale, B).status_code == 409
    assert send(client, midnight, B).status_code == 400
    assert send(client, midnight, B, edition="revised").status_code == 303
    done = state(client, sid)
    assert len(delivered_pages(done)) == 2
    for edit in ("missing", "wrong_clock", "future_edition"):
        broken = done.model_dump(mode="json")
        if edit == "missing":
            broken["timeline"].pop()
        elif edit == "wrong_clock":
            broken["timeline"][-1]["recorded_world_time"]["minute_of_day"] = 1
        else:
            broken["timeline"][-1]["handout_delivery"]["revised"] = False
            broken["audit_log"][-1]["details"]["delivery"]["revised"] = False
        with pytest.raises(ValidationError):
            SessionState.model_validate(broken)
    assert all(TITLE not in e.model_dump_json() for e in done.timeline)
    assert TITLE not in AiTurnContextBuilder(client.app.state.session_service).build_context(
        sid, role=AiTableRole.KEEPER).to_stable_json()
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == done
        for who, expected in ((A, FIRST), (B, LAST), (C, None), (D, None)):
            with _network_client(reopened.app) as browser:
                _join(browser, who, sid)
                url = f"/app/sessions/{sid}/investigator/{who}"
                assert ("阅读我收到的资料附页" in browser.get(url).text) == bool(expected)
                page = browser.get(url + "/recap", params={"clue_q": TITLE})
                assert page.status_code == 200 and page.headers["Cache-Control"] == "no-store"
                assert f"找到 {int(bool(expected))} 条线索。" in page.text
                for text in (FIRST, LAST):
                    assert (escape(text) in page.text) == (text == expected)
                public = browser.get(url + "/recap/export", params={"scope": "public", "format": "json"})
                assert public.status_code == 200 and TITLE not in public.text
                assert browser.post(endpoint(done), data=form(done, C, edition="revised"),
                                    headers={"origin": LOCAL_ORIGIN}).status_code == 403
        rollback = reopened.post(f"/sessions/{sid}/rollback", json={"target_version": first.state_version})
        assert rollback.status_code == 200
        back = state(reopened, sid)
        assert len(delivered_pages(back)) == 1 and not investigator_inserts(back, actor_id=B)
        assert send(reopened, back, B).status_code == 303


def test_knowledge_and_form_validation_are_all_or_nothing(client: TestClient) -> None:
    sid = start(client, timed=False)
    _submit(client, sid, A, "我试着辨认水尺旁的残页。")
    active = state(client, sid)
    assert _resolve(client, sid, active.keeper_id, _source(client, sid, A),
                    active.scenario.clues[0].clue_id, outcome="partial_fail_forward").status_code == 303
    give(client, sid, 1, (A, B))
    assert send(client, state(client, sid), A).status_code == 400
    give(client, sid, 0)
    ready = state(client, sid)
    url = endpoint(ready)
    data = form(ready, A)
    for change in ({"confirmed": "false"}, {"text": "篡改"}, {"reader__investigator-3": "true"},
                   {"reader__investigator-4": "true"}, {"reader__other": "true"}, {"operator_id": A},
                   {"edition": "revised"}, {"expected_state_version": ""}):
        assert client.post(url, data=data | change).status_code in (400, 403)
    assert client.post(url, content=urlencode(data) + "&confirmed=true",
                       headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 400
    assert state(client, sid) == ready
    assert send(client, ready, A, B).status_code == 303
    saved = state(client, sid)
    assert len(delivered_pages(saved)) == 2
    for override in ({"visibility_scope": "public"}, {"hallucination_flag": True},
                     {"handout_delivery": {"clue_id": saved.scenario.clues[0].clue_id, "readers": [C], "revised": False}}):
        payload = saved.model_dump(mode="json")
        payload["timeline"][-1].update(override)
        with pytest.raises(ValidationError):
            SessionState.model_validate(payload)
    assert conclude(client, saved).status_code == 201
    assert send(client, state(client, sid), C).status_code >= 400
    child = _create_follow_up(client, sid, _form(client, sid))
    for actor, character in state(client, child).character_states.items():
        assert (TITLE in character.case_memory_history[-1].model_dump_json()) == (actor in {A, B})
