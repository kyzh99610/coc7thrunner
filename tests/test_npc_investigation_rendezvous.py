from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from coc_runner.domain.models import CombatContext, SessionState, ViewerRole
from tests.test_authored_npc_schedule import clock, state
from tests.test_keeper_npc_investigation import REPORT, SECRET, _fix_roll, _introduce, _post, _start
from tests.test_keeper_npc_relocation import _save
from tests.test_keeper_npc_schedule import _advance
from tests.test_keeper_timed_plot import move, setup


def split_team(client: TestClient, *, count: int = 4, private: bool = False) -> SessionState:
    sid = setup(client, count)
    _introduce(client, sid, only_first=private)
    assert clock(client, sid).status_code == 201
    assert _start(client, state(client, sid)).status_code == 303
    move(client, state(client, sid), "investigator-1", 1)
    if count > 2:
        move(client, state(client, sid), "investigator-2", 1)
    _advance(client, sid, minutes=30)
    assert _post(client, state(client, sid), "roll").status_code == 303
    return state(client, sid)


def meet(client: TestClient, current: SessionState, **changes: Any) -> Response:
    scene = current.scenario.scenes[1].scene_id
    fields = {"delivery": f"rendezvous:{scene}", "arrival_confirmed": "true",
              "recipient__investigator-1": "true", "narration": REPORT}
    return _post(client, current, "report", **(fields | changes))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_keeper_brings_companion_to_one_group_without_moving_players(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, count: int,
) -> None:
    _fix_roll(monkeypatch, total_at_most=30)
    before = split_team(client, count=count)
    sid = before.session_id
    target = before.scenario.scenes[1]
    npc = before.npc_investigations[0].npc_id
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert f'value="rendezvous:{target.scene_id}"' in page and "确认移动同伴" in page
    assert meet(client, before, share_linked_clue="true").status_code == 303
    after = state(client, sid)
    assert after.state_version == before.state_version + 1
    assert after.current_scene == before.current_scene and after.investigator_scenes == before.investigator_scenes
    assert after.canonical_state.world_time_state == before.canonical_state.world_time_state
    assert after.canonical_state.npc_runtime[npc].active_scene_id == target.scene_id
    assert after.scenario.clues[0].owner_actor_ids == ["investigator-1"]
    relocation, report = after.timeline[-2:]
    assert relocation.visibility_scope.value == "kp_only"
    assert relocation.structured_payload["type"] == "keeper_npc_relocation"
    assert report.visible_to == ["investigator-1"] and REPORT in report.text and "赶来碰面" in report.text
    assert after.npc_investigations[0].report_event_id == report.event_id
    for i in range(1, count + 1):
        actor = f"investigator-{i}"
        seen = after.canonical_state.npc_last_seen_by_actor.get(actor, {}).get(npc)
        if i == 1 or (i == 2 and count > 2):
            assert seen and seen.observed_at == report.created_at
        else:
            assert seen == before.canonical_state.npc_last_seen_by_actor.get(actor, {}).get(npc)
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR)
        public = view.model_dump_json()
        assert (REPORT in public) == (i == 1)
        assert (after.scenario.clues[0].text in public) == (i == 1)
        assert SECRET not in public and "已核对路程" not in public
    assert meet(client, after).status_code == 400 and state(client, sid) == after


def test_never_guess_destination_or_move_on_failed_meeting(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch)
    current = split_team(client)
    sid = current.session_id
    for changes in (
        {"delivery": "remote"}, {"delivery": "in_person"}, {"delivery": "rendezvous:"},
        {"delivery": "rendezvous:missing"}, {"delivery": f"rendezvous:{current.scenario.scenes[0].scene_id}"},
        {"arrival_confirmed": ""}, {"confirmed": "false"}, {"share_linked_clue": "true"},
        {"recipient__investigator-4": "true"},
    ):
        result = meet(client, current, **changes)
        assert result.status_code == 400 and REPORT in result.text
        assert state(client, sid) == current
    move(client, current, "investigator-1", 0)
    assert meet(client, current).status_code == 409
    moved = state(client, sid)
    assert meet(client, moved).status_code == 400 and state(client, sid) == moved


def test_unauthorized_witness_and_combat_block_meeting(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch)
    before = split_team(client, private=True)
    assert meet(client, before, **{"recipient__investigator-2": "true"}).status_code == 400
    assert state(client, before.session_id) == before
    before.combat_context = CombatContext()
    _save(client, before.session_id, before)
    during = state(client, before.session_id)
    assert meet(client, during).status_code == 400 and state(client, before.session_id) == during


def test_other_pending_job_blocks_departure_but_not_remote_contact(
    client: TestClient, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fix_roll(monkeypatch)
    before = split_team(client)
    assert _start(client, before, assignment="核对装货记录", clue_id="").status_code == 303
    busy = state(client, before.session_id)
    page = client.get(f"/app/sessions/{before.session_id}/keeper").text
    assert 'value="rendezvous:' not in page and "另有查访未结算" in page
    assert meet(client, busy).status_code == 400 and state(client, before.session_id) == busy
    assert meet(client, busy, delivery="remote", arrival_confirmed="").status_code == 303


def test_racing_meetings_commit_one_move_and_one_report(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _fix_roll(monkeypatch)
    before = split_team(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: meet(client, before).status_code, range(2))) == [303, 409]
    after = state(client, before.session_id)
    assert len(after.timeline) == len(before.timeline) + 2
    assert after.state_version == before.state_version + 1
