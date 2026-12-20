from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import KeeperNpcStateRequest, PlayerActionRequest, SessionState
from coc_runner.main import create_app
from tests.test_authored_npc_schedule import state
from tests.test_investigator_clue_comparison import SHEET, _add
from tests.test_investigator_clue_references import NEWER, ORIGINAL, _setup, _submit
from tests.test_investigator_travel_request import choose, view


ALAN = "npc.fog_harbor.alan"
SHEN = "npc.fog_harbor.shen"
QUESTION = "我把这一页递到她面前，问她见过这个编号吗？"
ANSWER = "我只认得纸上的水印。"


def meet(client: TestClient, sid: str, npc_id: str = ALAN) -> None:
    current = state(client, sid)
    assert client.post(f"/sessions/{sid}/keeper/narration", json={
        "operator_id": current.keeper_id, "expected_state_version": current.state_version,
        "narration_text": "有人来柜台交班。", "visibility_scope": "public", "narration_confirmed": True,
        "npc_outcome": {"npc_id": npc_id, "stance": "谨慎", "present_in_current_scene": True,
                        "update_confirmed": True},
    }).status_code == 201


def show(client: TestClient, current: SessionState, clue: str, *, actor: str = "investigator-1",
         npc: str = ALAN, **fields: str) -> int:
    return choose(client, current, actor=actor, clue_id=clue, show_to_npc_id=npc,
                  travel_destination_scene_id="", action_text=QUESTION, **fields).status_code


def reply(client: TestClient, current: SessionState, **options: str) -> int:
    source, = inspect_player_turn(current).source_actions
    fields = {"operator_id": current.keeper_id, "expected_state_version": str(current.state_version),
              "source_player_action_id": source.action_id, "npc_id": ALAN,
              "kind": "statement", "text": ANSWER, "dialogue_confirmed": "true", "clue_seen": "true"}
    return client.post(f"/app/sessions/{current.session_id}/keeper/npc-dialogue-resolution",
                       data=fields | options, follow_redirects=False).status_code


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_only_a_confirmed_exchange_counts_and_no_bystander_learns_it(client: TestClient, count: int) -> None:
    sid, _, actors, clue = _setup(client, count, private=count != 3)
    meet(client, sid)
    page = f"/app/sessions/{sid}/investigator/{actors[0]}"
    assert 'aria-label="当面出示给谁"' in client.get(page).text
    assert show(client, state(client, sid), clue) == 303
    before = state(client, sid)
    assert not before.npc_conversations
    action, = inspect_player_turn(before).source_actions
    assert action.visible_to == actors[:1]
    assert 'name="clue_seen"' in client.get(f"/app/sessions/{sid}/keeper").text
    assert reply(client, before) == 303
    with TestClient(create_app(client.app.state.settings)) as reopened:
        after = state(reopened, sid)
        record, = after.npc_conversations
        assert (record.briefed_clue_id, record.heard_by_actor_ids) == (clue, actors[:1])
        assert after.scenario == before.scenario and after.canonical_state == before.canonical_state
        assert "已看过出示的材料" in reopened.get(page + "/recap").text
        assert "出示了「待核对的夜班抄录」" in reopened.get(f"/app/sessions/{sid}/keeper").text
        for actor in actors[1:]:
            projection = view(reopened, sid, actor)
            assert QUESTION not in projection and ANSWER not in projection and "briefed_clue_id" not in projection
            if count != 3:
                assert ORIGINAL not in projection and clue not in projection


def test_unknown_hidden_absent_and_wrong_recipient_never_learn(client: TestClient) -> None:
    sid, _, actors, clue = _setup(client, private=True)
    initial = state(client, sid)
    assert show(client, initial, clue) == 400
    assert show(client, initial, clue, npc="ghost") == 400
    assert state(client, sid) == initial
    meet(client, sid)
    meet(client, sid, SHEN)
    current = state(client, sid)
    assert show(client, current, clue, actor=actors[1]) == 400
    assert show(client, current, "") == 400
    assert show(client, current, clue, comparison_clue_2="other") == 400
    assert _submit(client, sid, actors[0], clue, show_to_npc_id=ALAN).status_code == 403
    assert state(client, sid) == current
    assert show(client, current, clue) == 303
    pending = state(client, sid)
    assert reply(client, pending, npc_id=SHEN) == 400
    assert reply(client, pending, clue_seen="yes") == 400
    assert state(client, sid) == pending
    client.app.state.session_service.update_keeper_npc_state(sid, ALAN, KeeperNpcStateRequest(
        operator_id=pending.keeper_id, expected_state_version=pending.state_version, stance="谨慎",
        known_to_investigators=True, present_in_current_scene=False, public_note="柜员离开。", update_confirmed=True,
    ))
    absent = state(client, sid)
    assert reply(client, pending) == 409
    assert reply(client, absent) == 400
    assert state(client, sid) == absent


def test_reference_is_not_disclosure_and_keeper_can_respond_without_accepting(client: TestClient) -> None:
    sid, _, _, clue = _setup(client)
    meet(client, sid)
    assert show(client, state(client, sid), clue, npc="") == 303
    pending = state(client, sid)
    assert reply(client, pending) == 400
    assert state(client, sid) == pending
    assert reply(client, pending, clue_seen="false") == 303
    assert show(client, state(client, sid), clue) == 303
    assert reply(client, state(client, sid), clue_seen="false") == 303
    assert all(not r.briefed_clue_id for r in state(client, sid).npc_conversations)


def test_corrected_material_cannot_be_silently_substituted(client: TestClient) -> None:
    sid, keeper, _, clue = _setup(client)
    meet(client, sid)
    assert show(client, state(client, sid), clue) == 303
    assert client.post(f"/app/sessions/{sid}/keeper/clues/{clue}/correction", data={
        "operator_id": keeper, "expected_state_version": state(client, sid).state_version,
        "text": NEWER, "reason": "抄写有误", "correction_confirmed": "true",
    }).status_code == 200
    pending = state(client, sid)
    assert reply(client, pending) == 400
    assert state(client, sid) == pending
    assert reply(client, pending, clue_seen="false") == 303


def test_race_and_corrupted_save_cannot_invent_an_exchange(client: TestClient) -> None:
    sid, _, actors, clue = _setup(client)
    meet(client, sid)
    current = state(client, sid)
    with pytest.raises(ValueError):
        client.app.state.session_service.submit_player_action(sid, PlayerActionRequest(
            actor_id=actors[0], action_text=QUESTION, expected_state_version=current.state_version,
            structured_action={"type": "free_text_action", "briefed_clue_id": clue},
        ))
    assert show(client, current, clue) == 303
    pending = state(client, sid)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: reply(client, pending), range(2))) == [303, 409]
    saved = state(client, sid)
    assert len(saved.npc_conversations) == 1
    for change in ({"npc_id": SHEN}, {"heard_by_actor_ids": actors[1:2]}, {"source_event_id": "missing"},
                   {"briefed_clue_id": saved.scenario.clues[0].clue_id}):
        bad = saved.model_dump(mode="json")
        bad["npc_conversations"][0].update(change)
        with pytest.raises(ValidationError, match="出示记录"):
            SessionState.model_validate(bad)


def test_showing_a_set_requires_consent_and_preserves_one_private_exchange(client: TestClient) -> None:
    sid, _, actors, clue = _setup(client)
    second = _add(client, sid, actors[:1], SHEET)
    third = _add(client, sid, actors[:1], "包裹的封条。")
    fourth = _add(client, sid, actors[:1], "背面有蓝色编号。")
    meet(client, sid)
    initial = state(client, sid)
    materials = dict(comparison_clue_2=second, comparison_clue_3=third, comparison_clue_4=fourth)
    assert show(client, initial, clue, **materials) == 400
    assert show(client, initial, clue, show_comparisons="yes", **materials) == 400
    assert show(client, initial, clue, npc="", show_comparisons="true", **materials) == 400
    assert show(client, initial, clue, actor=actors[1], show_comparisons="true", **materials) == 400
    assert state(client, sid) == initial
    assert show(client, initial, clue, show_comparisons="true", **materials) == 303
    pending = state(client, sid)
    host = client.get(f"/app/sessions/{sid}/keeper").text
    assert "看过「待核对的夜班抄录」「值班表" in host and "包裹的封条" in host and SHEET not in host
    assert reply(client, pending) == 303
    assert reply(client, pending) == 409
    with TestClient(create_app(client.app.state.settings)) as reopened:
        saved = state(reopened, sid)
        record, = saved.npc_conversations
        assert record.briefed_clue_ids == (clue, second, third, fourth)
        for other in actors[1:]:
            outsider = view(reopened, sid, other)
            for hidden in (QUESTION, ANSWER, second, third, fourth, "B27", "包裹的封条"):
                assert hidden not in outsider
    for tampered in ([second, third], [third, second, fourth], [second, second], []):
        bad = saved.model_dump(mode="json")
        bad["npc_conversations"][0]["additional_briefed_clue_ids"] = tampered
        with pytest.raises(ValidationError, match="出示记录"):
            SessionState.model_validate(bad)


def test_correcting_one_attachment_blocks_the_entire_briefing(client: TestClient) -> None:
    sid, keeper, actors, clue = _setup(client)
    second = _add(client, sid, actors[:1], SHEET)
    meet(client, sid)
    assert show(client, state(client, sid), clue, comparison_clue_2=second, show_comparisons="true") == 303
    assert client.post(f"/app/sessions/{sid}/keeper/clues/{second}/correction", data={
        "operator_id": keeper, "expected_state_version": state(client, sid).state_version,
        "text": NEWER, "reason": "编号有误", "correction_confirmed": "true",
    }).status_code == 200
    pending = state(client, sid)
    assert reply(client, pending) == 400
    assert state(client, sid) == pending
    assert reply(client, pending, clue_seen="false") == 303
    assert not state(client, sid).npc_conversations[0].briefed_clue_ids
