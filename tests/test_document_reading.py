from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from html import escape

from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
import pytest

from coc_runner.api.routes.scenario_authoring import draft_form_values, parse_draft
from coc_runner.api.web_handout_delivery import investigator_reading_hints
from coc_runner.domain.character_creation import reading_language_score
from coc_runner.domain.models import SessionState
from coc_runner.domain.scenario_authoring import ScenarioAuthoringDraft
from coc_runner.domain.scenario_handouts import delivered_pages, investigator_inserts, page_offers
from coc_runner.main import create_app
from tests.test_authored_npc_placement import move, update
from tests.test_authored_npc_schedule import clock, state
from tests.test_authored_opening_time import activate
from tests.test_handout_delivery import A, B, C, D, FIRST, LAST, TITLE, endpoint, form, give, manuscript
from tests.test_imported_character_review import SAMPLE, _form, _url
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_clock_plan import plan, skip
from tests.test_keeper_npc_schedule import _advance
from tests.test_original_scenario_authoring import create, form_payload
from tests.test_web_session_role_access import LOCAL_ORIGIN, _network_client


def reading_draft(*, checkpoint: bool = False) -> ScenarioAuthoringDraft:
    payload = manuscript().model_dump(mode="json")
    payload["clues"][0]["handout_insert"]["reading"] = {
        "language": "德语", "minimum": 45, "interpreters": [1], "study_scene": 1, "study_minutes": 40,
    }
    payload["npcs"][0].update(name="秘密译者", initial_scene=1)
    payload["scenes"][1]["entry_policy"] = "open"
    if checkpoint:
        payload["timed_plot"] = [{"key": 1, "title": "暗门开启", "scene": 1, "game_day": 1,
                                  "hour": 23, "minute": 50, "clock_checkpoint": True, "keeper_note": "先看水位。"}]
    return ScenarioAuthoringDraft.model_validate(payload)


def setup_case(client: TestClient, *, checkpoint: bool = False, card: bool = False) -> str:
    client.get("/app/scenarios/new")
    fields = form_payload(count=4) | draft_form_values(reading_draft(checkpoint=checkpoint))
    if card:
        source = client.app.state.knowledge_service.import_uploaded_character_sheet(
            filename="Bruce vain.xlsx", workbook_bytes=SAMPLE.read_bytes(),
        ).source
        values = _form(source)
        values["skills_text"] += "\n外语(德语)=45"
        assert client.post(_url(source), data=values, follow_redirects=False).status_code == 303
        fields.update(investigator_1_source_id=source.source_id, investigator_1_name="")
    sid = create(client, fields)
    activate(client, sid)
    assert clock(client, sid).status_code == 201
    give(client, sid, 0, (A, B, C, D))
    give(client, sid, 1, (A, B, C, D))
    return sid


def deliver(client: TestClient, current: SessionState, actor: str, method: str, **changes: str) -> Response:
    return client.post(endpoint(current), data=form(current, actor) | {"method": method} | changes,
                       follow_redirects=False)


def study_data(current: SessionState, actor: str, minutes: int) -> dict[str, str]:
    return {"study_confirmed": "true", "operator_id": current.keeper_id, "reader": actor,
            "minutes": str(minutes), "expected_state_version": str(current.state_version)}


def study(client: TestClient, current: SessionState, actor: str, minutes: int) -> Response:
    return client.post(endpoint(current) + "/study", data=study_data(current, actor, minutes), follow_redirects=False)


def test_reading_conditions_round_trip_with_fallbacks_and_no_guessed_native_language() -> None:
    draft = reading_draft()
    fields = draft_form_values(draft)
    assert parse_draft(fields) == draft
    assert reading_language_score({"母语": 85, "外语（英语）": 70, "历史": 55}, "德语") is None
    assert reading_language_score({"母语：德语": 73}, "德语") == 73
    assert reading_language_score({"外语( 德语 )": 45}, "德语") == 45
    prefix = "clue_1_insert_"
    for change in ({"minimum": "0"}, {"minimum": "101"}, {"language": ""}, {"language": "母语"},
                   {"interpreters": "1，1"}, {"interpreters": "2"}, {"interpreters": "1,"},
                   {"study_scene": ""}, {"study_scene": "4"}, {"study_minutes": "0"},
                   {"study_scene": "", "study_minutes": "", "interpreters": ""}):
        with pytest.raises(ValueError):
            parse_draft(fields | {prefix + k: v for k, v in change.items()})


def test_self_interpreter_and_override_are_individual_and_private(client: TestClient) -> None:
    sid = setup_case(client, card=True)
    original = state(client, sid)
    assert deliver(client, original, B, "self").status_code == 400
    assert deliver(client, original, A, "self", **{f"reader__{B}": "true"}).status_code == 400
    assert deliver(client, original, B, "npc:1").status_code == 400
    assert deliver(client, original, B, "").status_code == 400
    assert deliver(client, original, B, "ruling", reason="   ").status_code == 400
    assert state(client, sid) == original
    with _network_client(client.app) as player:
        _join(player, B, sid)
        root = f"/app/sessions/{sid}/investigator/{B}"
        text = player.get(root).text
        assert "德语原件" in text and "秘密译者" not in text and TITLE not in text
        assert player.post(endpoint(original) + "/study", data=study_data(original, A, 40),
                           headers={"origin": LOCAL_ORIGIN}).status_code == 403
    assert deliver(client, original, A, "self").status_code == 303
    saved = state(client, sid)
    key = saved.scenario.clues[0].clue_id
    assert delivered_pages(saved)[key, A].reading.score == 45
    assert update(client, sid, saved.scenario.npcs[0].npc_id).status_code == 201
    introduced = state(client, sid)
    assert page_offers(introduced)[key].reading_options[B].interpreters == {1: "秘密译者"}
    assert investigator_reading_hints(introduced, B) == investigator_reading_hints(original, B)
    assert deliver(client, introduced, B, "npc:2").status_code == 400
    assert deliver(client, introduced, B, "npc:1").status_code == 303
    note = "特殊私档：按桌上约定认出自家的字迹。<仅此一份>"
    assert deliver(client, state(client, sid), D, "ruling", reason=note).status_code == 303
    assert escape(note) in client.get(f"/app/sessions/{sid}/keeper").text
    for role in (A, B, C, D):
        with _network_client(client.app) as player:
            _join(player, role, sid)
            path = f"/app/sessions/{sid}/investigator/{role}"
            recap = player.get(path + "/recap").text
            assert (escape(FIRST) in recap) == (role != C)
            assert "特殊私档" not in recap + player.get(path).text
            assert LAST not in recap
    assert not state(client, sid).canonical_state.world_time_state.elapsed_minutes_total


def test_timed_study_stops_at_event_resumes_without_double_counting_and_rewinds(client: TestClient) -> None:
    sid = setup_case(client, checkpoint=True)
    active = state(client, sid)
    key = active.scenario.clues[0].clue_id
    assert deliver(client, active, C, "study").status_code == 400
    assert study(client, active, C, 41).status_code == 400
    assert study(client, active, C, 40).status_code == 303
    paused = state(client, sid)
    assert paused.canonical_state.world_time_state.elapsed_minutes_total == 20
    assert page_offers(paused)[key].reading_options[C].remaining == 20
    assert not investigator_inserts(paused, actor_id=C)
    assert key not in paused.timeline[-1].model_dump_json()
    for tamper in ("wrong_reader", "public", "remove"):
        damaged = paused.model_dump(mode="json")
        if tamper == "wrong_reader":
            damaged["audit_log"][-1]["details"]["handout_study"]["actor_id"] = B
        elif tamper == "public":
            damaged["timeline"][-2]["visibility_scope"] = "public"
        else:
            damaged["timeline"].pop(-2)
        with pytest.raises(ValidationError):
            SessionState.model_validate(damaged)
    assert study(client, paused, C, 20).status_code == 409
    assert study(client, active, C, 40).status_code == 409
    assert state(client, sid) == paused
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as reopened:
        skip(reopened, sid, 0)
        _advance(reopened, sid, 10)
        next_turn = state(reopened, sid)
        assert page_offers(next_turn)[key].reading_options[C].remaining == 20
        assert study(reopened, next_turn, C, 20).status_code == 303
        ready = state(reopened, sid)
        assert not investigator_inserts(ready, actor_id=C)
        assert deliver(reopened, ready, C, "study").status_code == 400
        assert deliver(reopened, ready, B, "study", edition="revised").status_code == 400
        assert deliver(reopened, ready, C, "study", edition="revised").status_code == 303
        done = state(reopened, sid)
        assert LAST in investigator_inserts(done, actor_id=C)[key]
        reordered = done.model_dump(mode="json")
        events = reordered["timeline"]
        events.insert(len(events) - 3, events.pop())
        with pytest.raises(ValidationError, match="不能在交付译文后"):
            SessionState.model_validate(reordered)
        assert study(reopened, done, C, 1).status_code == 400
        broken = done.model_dump(mode="json")
        credit = next(e for e in broken["audit_log"] if "handout_study" in e["details"])
        credit["details"]["elapsed_minutes"] = 19
        with pytest.raises(ValidationError):
            SessionState.model_validate(broken)
        assert reopened.post(f"/sessions/{sid}/rollback", json={"target_version": paused.state_version}).status_code == 200
        back = state(reopened, sid)
        assert not delivered_pages(back)
        assert page_offers(back)[key].reading_options[C].remaining == 20


def test_remote_and_concurrent_study_cannot_spend_time_twice(client: TestClient) -> None:
    sid = setup_case(client)
    move(client, sid, [B], 2)
    current = state(client, sid)
    assert study(client, current, B, 10).status_code == 400
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: study(client, current, A, 15), range(2)))
    assert sorted(response.status_code for response in responses) == [303, 409]
    after = state(client, sid)
    assert after.canonical_state.world_time_state.elapsed_minutes_total == 15
    assert page_offers(after)[after.scenario.clues[0].clue_id].reading_options[A].remaining == 25


def test_unfinished_time_plan_and_tampered_or_cross_origin_forms_do_not_start_study(client: TestClient) -> None:
    sid = setup_case(client, checkpoint=True)
    active = state(client, sid)
    url = endpoint(active) + "/study"
    body = study_data(active, B, 10)
    for invalid in ({"minutes": "-1"}, {"minutes": "0"}, {"minutes": "1.5"}, {"study_confirmed": "false"},
                    {"operator_id": B}, {"reader": "forged"}, {"clue_id": "fake"}, {"expected_state_version": "bad"}):
        assert client.post(url, data=body | invalid).status_code in (400, 403)
    with _network_client(client.app) as keeper:
        _join(keeper, "keeper", sid)
        assert keeper.get(f"/app/sessions/{sid}/keeper").status_code == 200
        assert keeper.post(url, data=body, headers={"origin": "https://invalid.example"}).status_code == 403
        assert keeper.post(endpoint(active), data=form(active, B), headers={"origin": "https://invalid.example"}).status_code == 403
    assert state(client, sid) == active
    assert plan(client, sid, "start", hours=0, minutes=40, label="等渡轮").status_code == 303
    paused = state(client, sid)
    assert paused.pending_clock_plan.remaining_minutes == 20
    skip(client, sid, 0)
    before = state(client, sid)
    assert study(client, before, B, 10).status_code == 400
    assert state(client, sid) == before
    assert plan(client, sid, "discard").status_code == 303
    assert study(client, state(client, sid), B, 10).status_code == 303
