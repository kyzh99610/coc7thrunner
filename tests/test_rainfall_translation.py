"""Play the optional calibration tag without gating the route to the well."""
from fastapi.testclient import TestClient

from coc_runner.domain.scenario_handouts import investigator_inserts, page_offers
from tests.test_authored_npc_placement import focus, move, update
from tests.test_document_reading import deliver, study, study_data
from tests.test_document_study import declare, resolve, roll
from tests.test_handout_delivery import A, B, C, D, form, give
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_clock_plan import skip
from tests.test_keeper_supervised_combined_skill_check import RecordingDiceBackend
from tests.test_missing_rainfall_playable import discover, reach, setup_table, state
from tests.test_web_session_role_access import _network_client


def test_dictionary_and_interpreter_are_different_private_routes(client: TestClient) -> None:
    sid = setup_table(client, 4)
    give(client, sid, 0)
    initial = state(client, sid)
    clue = initial.scenario.clues[0].clue_id
    assert deliver(client, initial, B, "npc:2").status_code == 400
    assert study(client, initial, A, 25).status_code == 303
    stopped = state(client, sid)
    assert stopped.canonical_state.world_time_state.elapsed_minutes_total == 20
    assert page_offers(stopped)[clue].reading_options[A].remaining == 5
    for checkpoint in (0, 1):
        assert study(client, state(client, sid), A, 5).status_code == 409
        skip(client, sid, checkpoint)
    assert study(client, state(client, sid), A, 5).status_code == 303
    ready = state(client, sid)
    assert not investigator_inserts(ready, actor_id=A)
    assert deliver(client, ready, A, "study").status_code == 303

    move(client, sid, [B, C], 2)
    focus(client, sid, B)
    assert study(client, state(client, sid), B, 1).status_code == 400
    assert update(client, sid, initial.scenario.npcs[1].npc_id, public_note="宋絮正在校准室换卷。").status_code == 201
    assert deliver(client, state(client, sid), B, "npc:2").status_code == 303
    assert state(client, sid).canonical_state.world_time_state.elapsed_minutes_total == 25
    for actor in (A, B, C, D):
        with _network_client(client.app) as player:
            _join(player, actor, sid)
            text = player.get(f"/app/sessions/{sid}/investigator/{actor}/recap").text
            assert ("德语校准签" in text) == (actor != D)
            assert ("右针只穿留底纸" in text) == (actor in (A, B))


def test_solo_reader_can_go_to_well_without_translation(client: TestClient) -> None:
    sid = setup_table(client, 1)
    receipt = discover(client, sid, A, 1, "我想请林霜核对送达时间和章。")
    reach(client, sid, A, 4, receipt)
    arrived = state(client, sid)
    # reach() verifies the travel request and the investigator's arrival, not the Keeper's focus.
    assert arrived.canonical_state.world_time_state.elapsed_minutes_total == 0
    assert not investigator_inserts(arrived, actor_id=A)


def test_library_fallback_stops_at_both_clock_events_for_the_right_document(client: TestClient) -> None:
    sid = setup_table(client, 4)
    move(client, sid, [A, B, C], 2)
    focus(client, sid, A)
    give(client, sid, 2)
    initial = state(client, sid)
    key = initial.scenario.clues[2].clue_id
    url = f"/app/sessions/{sid}/keeper/clues/{key}/handout"
    assert client.post(url + "/study", data=study_data(initial, A, 10), follow_redirects=False).status_code == 303
    source = declare(client, sid)
    before = state(client, sid)
    reply = client.post(url + "/check", data={
        "operator_id": before.keeper_id, "expected_state_version": str(before.state_version),
        "check_confirmed": "true", "reader": A, "source_id": source,
    }, follow_redirects=False)
    assert reply.status_code == 303, reply.text[:200]
    backend = RecordingDiceBackend(99)
    assert roll(client, state(client, sid), backend).status_code == 303
    resolve(client, sid, source)
    failed = state(client, sid)
    assert client.post(url + "/study", data=study_data(failed, A, 15), follow_redirects=False).status_code == 303
    for i in (0, 1):
        paused = state(client, sid)
        assert page_offers(paused)[key].reading_options[A].remaining == 5
        assert client.post(url + "/study", data=study_data(paused, A, 5)).status_code == 409
        skip(client, sid, i)
    assert client.post(url + "/study", data=study_data(state(client, sid), A, 5), follow_redirects=False).status_code == 303
    ready = state(client, sid)
    assert client.post(url, data=form(ready, A) | {"method": "study"}, follow_redirects=False).status_code == 303
    done = state(client, sid)
    assert len(backend.requests) == 1
    assert "退件人留下的铅笔字" in investigator_inserts(done, actor_id=A)[key]
    assert not investigator_inserts(done, actor_id=B)
    assert done.canonical_state.world_time_state.elapsed_minutes_total == 25
