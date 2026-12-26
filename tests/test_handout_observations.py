from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.application.ai_provider_contracts import AiTableRole
from coc_runner.application.ai_turn_context import AiTurnContextBuilder
from coc_runner.application.player_turn_resolution import build_player_turn_token
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft, export_authored_draft
from coc_runner.domain.scenario_handouts import investigator_inserts, page_offers, received_pages
from coc_runner.main import create_app
from tests.test_authored_npc_placement import focus, move
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_opening_time import activate
from tests.test_authored_timed_plot_ending import conclude
from tests.test_handout_delivery import A, B, C, D, FIRST, LAST, TITLE, endpoint, form, give, manuscript, send
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_npc_schedule import _advance
from tests.test_long_scenario_authoring import EditorForm
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_original_scenario_follow_up import _create_follow_up, _form
from tests.test_tide_ticket import opening_tickets
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


THIRD = "凌晨的水尺\n<潮汐标记>青线"


def _draft() -> ScenarioAuthoringDraft:
    data = manuscript().model_dump(mode="json")
    data["clues"][0]["handout_insert"].update({
        "observation_scene": 1, "later_editions": [{"starts": {"day": 2, "time": "00:10"}, "text": THIRD}],
    })
    return ScenarioAuthoringDraft.model_validate(data)


def _start(client: TestClient) -> str:
    client.get("/app/scenarios/new")
    sid = create(client, form_payload(count=4) | draft_form_values(_draft()))
    activate(client, sid)
    give(client, sid, 0)
    give(client, sid, 1)
    assert send(client, state(client, sid), A, edition="observation-1").status_code == 400
    assert clock(client, sid).status_code == 201
    return sid


def test_author_can_add_editions_without_exposing_them_or_losing_incomplete_work(client: TestClient) -> None:
    fields = EditorForm(client.get("/app/scenarios/new").text).values
    fields.update(draft_form_values(manuscript()), clue_1_insert_observation_scene="1")
    assert "clue_1_insert_v3_text" not in fields
    response = client.post("/app/scenarios/expand", data=fields | {"add_row": "edition-1"})
    assert response.status_code == 200
    fields = EditorForm(response.text).values
    assert fields["clue_1_insert_v3_day"] == "" and "clue_1_insert_v4_day" not in fields
    fields.update(clue_1_insert_v3_day="2", clue_1_insert_v3_time="00:10",
                  clue_1_insert_v3_text=THIRD.replace("\n", "\r\n"))
    saved = client.post("/app/scenarios/workcopies/save", data=fields)
    assert saved.status_code == 200
    draft = parse_draft(EditorForm(saved.text).values)
    assert draft == _draft() == export_authored_draft(draft.compile("a" * 32))
    imported = client.post("/app/scenarios/import", files={
        "scenario_file": ("clock.json", draft.portable_json().encode(), "application/json"),
    })
    assert imported.status_code == 200 and escape(THIRD) in imported.text and THIRD not in imported.text
    assert parse_draft(EditorForm(imported.text).values) == draft
    assert not client.app.state.session_service.repository.list_sessions()


@pytest.mark.parametrize("edit", [
    {"observation_scene": ""}, {"observation_scene": "7"}, {"v3_time": "00:00"},
    {"v3_day": "1"}, {"v3_time": "25:13"}, {"v3_text": ""},
    {"v5_day": "3", "v5_time": "12:00", "v5_text": "不连续"},
    {"language": "英语", "minimum": "30", "study_scene": "1", "study_minutes": "20"},
])
def test_invalid_schedule_or_bypassing_translation_is_rejected(edit: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        parse_draft(draft_form_values(_draft()) | {f"clue_1_insert_{key}": value for key, value in edit.items()})


def test_observations_follow_actual_visits_not_global_time(client: TestClient) -> None:
    sid = _start(client)
    keeper = f"/app/sessions/{sid}/keeper"
    first = state(client, sid)
    assert escape(FIRST) in client.get(keeper).text and escape(THIRD) not in client.get(keeper).text
    assert send(client, first, A, edition="original").status_code == 400
    assert send(client, first, A, D, edition="observation-1").status_code == 400
    assert send(client, first, A, edition="observation-1").status_code == 303
    saved = state(client, sid)
    for who in (A, B, C, D):
        assert (build_player_turn_token(first, actor_id=who) == build_player_turn_token(saved, actor_id=who)) == (who != A)
    assert send(client, saved, A, B, edition="observation-1").status_code == 400
    _advance(client, sid, 29)
    stale = state(client, sid)
    key = stale.scenario.clues[0].clue_id
    assert page_offers(stale)[key].edition == "observation-1"
    _advance(client, sid, 1)
    midnight = state(client, sid)
    assert send(client, stale, B, edition="observation-1").status_code == 409
    assert send(client, midnight, A, edition="observation-1").status_code == 400
    assert send(client, midnight, B, edition="observation-2").status_code == 303
    _advance(client, sid, 12)
    current = state(client, sid)
    assert send(client, current, A, edition="observation-2").status_code == 400
    assert send(client, current, A, C, edition="observation-3").status_code == 303
    done = state(client, sid)
    assert not received_pages(done, actor_id=D)
    assert [o.when for o in received_pages(done, actor_id=A)[key].observations] == [
        "第 5 日 23:30", "第 6 日 00:12",
    ]
    assert all(TITLE not in event.model_dump_json() for event in done.timeline)
    assert THIRD not in AiTurnContextBuilder(client.app.state.session_service).build_context(
        sid, role=AiTableRole.KEEPER).to_stable_json()
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        assert state(reopened, sid) == done
        for actor, visible in ((A, (FIRST, THIRD)), (B, (LAST,)), (C, (THIRD,)), (D, ())):
            with _network_client(reopened.app) as browser:
                _join(browser, actor, sid)
                url = f"/app/sessions/{sid}/investigator/{actor}/recap"
                page = browser.get(url)
                assert page.status_code == 200 and page.headers["cache-control"] == "no-store"
                assert ("对照我的记录" in page.text) == (actor == A)
                assert "observation-" not in page.text and "<潮汐标记>" not in page.text
                for text in (FIRST, LAST, THIRD):
                    assert (escape(text) in page.text) == (text in visible)
                search = browser.get(url, params={"clue_q": "凌晨的水尺"})
                assert f"找到 {int(THIRD in visible)} 条线索。" in search.text
                public = browser.get(url + "/export", params={"scope": "public", "format": "json"})
                assert public.status_code == 200 and TITLE not in public.text
                assert browser.post(endpoint(done), data=form(done, B, edition="observation-3"),
                                    headers={"origin": LOCAL_ORIGIN}).status_code == 403
        assert reopened.post(f"/sessions/{sid}/rollback", json={"target_version": saved.state_version}).status_code == 200
        back = state(reopened, sid)
        assert FIRST in investigator_inserts(back, actor_id=A)[key]
        assert THIRD not in investigator_inserts(back, actor_id=A)[key]
        assert not received_pages(back, actor_id=B)
        _advance(reopened, sid, 30)
        assert send(reopened, state(reopened, sid), A, edition="observation-2").status_code == 303


def test_two_keeper_tabs_cannot_record_the_same_visit_twice(client: TestClient) -> None:
    sid = _start(client)
    initial = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda _: send(client, initial, A, B, edition="observation-1").status_code, range(2)))
    assert sorted(codes) == [303, 409]
    done = state(client, sid)
    assert done.state_version == initial.state_version + 1
    key = done.scenario.clues[0].clue_id
    for actor in (A, B):
        assert len(received_pages(done, actor_id=actor)[key].observations) == 1
    assert page_offers(done)[key].recipients == (C,)


def test_receipts_must_match_the_clock_even_when_revised_flag_is_unchanged(client: TestClient) -> None:
    sid = _start(client)
    _advance(client, sid, 42)
    assert send(client, state(client, sid), A, edition="observation-3").status_code == 303
    current = state(client, sid)
    for number in (2, None, True, 7):
        data = current.model_dump(mode="json")
        data["timeline"][-1]["handout_delivery"]["observation"] = number
        data["audit_log"][-1]["details"]["delivery"]["observation"] = number
        with pytest.raises(ValidationError):
            SessionState.model_validate(data)


def test_revisit_in_follow_up_starts_a_new_case_without_reissuing_prior_knowledge(client: TestClient) -> None:
    sid = _start(client)
    assert send(client, state(client, sid), A, edition="observation-1").status_code == 303
    _advance(client, sid, 1440)
    assert send(client, state(client, sid), B, edition="observation-3").status_code == 303
    assert conclude(client, state(client, sid)).status_code == 201
    child = _create_follow_up(client, sid, _form(client, sid) | draft_form_values(_draft()))
    current = state(client, child)
    for actor, character in current.character_states.items():
        archived = character.case_memory_history[-1].model_dump_json()
        assert ("铅笔字" in archived) == (actor == A)
        assert ("凌晨的水尺" in archived) == (actor == B)
        assert not received_pages(current, actor_id=actor)
    assert page_offers(current)[current.scenario.clues[0].clue_id].edition == "observation-1"


def test_ticket_is_single_issue_but_board_needs_presence_for_every_reading(client: TestClient) -> None:
    sid = opening_tickets(client)
    now = state(client, sid)
    ticket, board = now.scenario.clues
    url = endpoint(now).replace(ticket.clue_id, board.clue_id)
    assert send(client, now, A).status_code == 303
    assert client.post(url, data=form(state(client, sid), A, B, C, D, edition="observation-1"),
                       follow_redirects=False).status_code == 303
    move(client, sid, [B], 2)
    _advance(client, sid, 1)
    mixed = form(state(client, sid), A, B, edition="observation-2")
    assert client.post(url, data=mixed).status_code == 400
    focus(client, sid, B)
    assert not page_offers(state(client, sid))[board.clue_id].recipients
    assert client.post(url, data=form(state(client, sid), B, edition="observation-2")).status_code == 400
    focus(client, sid, A)
    _advance(client, sid, 2)
    assert client.post(url, data=form(state(client, sid), A, edition="observation-4"),
                       follow_redirects=False).status_code == 303
    done = state(client, sid)
    assert send(client, done, A, edition="revised").status_code == 400
    assert "胳膊开始发抖" in investigator_inserts(done, actor_id=A)[board.clue_id]
    assert "胳膊开始发抖" not in investigator_inserts(done, actor_id=B)[board.clue_id]
