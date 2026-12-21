"""Play the optional calibration tag without gating the route to the well."""
from fastapi.testclient import TestClient

from coc_runner.domain.scenario_handouts import investigator_inserts, page_offers
from tests.test_authored_npc_placement import focus, move, update
from tests.test_document_reading import deliver, study
from tests.test_handout_delivery import A, B, C, D, give
from tests.test_investigator_navigation_and_recap import _join
from tests.test_keeper_clock_plan import skip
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
