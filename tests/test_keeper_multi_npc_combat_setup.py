from __future__ import annotations

from base64 import urlsafe_b64encode
from copy import deepcopy
from html import escape
import re
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

from coc_runner.api.web_combat_start import combat_distance_field, render_combat_start_selection
from coc_runner.domain.models import KeeperInvestigatorSceneRequest, KeeperNpcStateRequest
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_keeper_supervised_automatic_fire_sweep import _sweep_scenario, _start_sweep_session, TARGET_A, TARGET_B
from tests.test_session_import import KEEPER_ID


def _distance(actor: str, npc: str) -> str:
    tokens = [urlsafe_b64encode(value.encode()).decode().rstrip("=") for value in (actor, npc)]
    return "combat_distance__" + ".".join(tokens)


def _state(client: TestClient, sid: str):
    return client.app.state.session_service.repository.get(sid)


def _setup(client: TestClient, count: int = 4, *, split: bool = False,
           introduce: tuple[str, ...] = (TARGET_A, TARGET_B), extra_npcs: int = 0) -> str:
    scenario = _sweep_scenario()
    scenario["scenes"].append({"scene_id": "scene.shelter", "title": "避风处", "summary": "远处的接应地点。", "revealed": True})
    for index in range(extra_npcs):
        npc = deepcopy(scenario["npcs"][0])
        npc.update(npc_id=f"npc.extra-{index}", name=f"现场人物{index}")
        scenario["npcs"].append(npc)
    for index, npc in enumerate(scenario["npcs"]):
        npc["combat_profile"]["dexterity"] = (55, 45)[index] if index < 2 else 30 + index
        npc["initial_scene_id"] = "scene.sweep-test"
    participants = [make_participant(f"investigator-{index}", f"调查员{index}") for index in range(1, count + 1)]
    for person, dexterity in zip(participants, (70, 60, 50, 40)):
        person["character"]["attributes"]["dexterity"] = dexterity
    started = client.post("/sessions/start", json={"keeper_id": KEEPER_ID, "keeper_name": "主持人",
        "scenario": scenario, "participants": participants})
    assert started.status_code == 201
    sid = started.json()["session_id"]
    assert client.post(f"/playtest/sessions/{sid}/keeper/lifecycle", data={
        "operator_id": KEEPER_ID, "target_status": "active"}).status_code == 200
    service = client.app.state.session_service
    if split:
        service.move_keeper_investigators(sid, KeeperInvestigatorSceneRequest(
            operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
            actor_ids=["investigator-3", "investigator-4"], target_scene_id="scene.shelter",
            reason="护送组去接应，只有前两人留守。", transition_confirmed=True))
    for npc in introduce:
        service.update_keeper_npc_state(sid, npc, KeeperNpcStateRequest(
            operator_id=KEEPER_ID, expected_state_version=_state(client, sid).state_version,
            stance="警惕", known_to_investigators=True, present_in_current_scene=True,
            public_note="此人在当地调查员面前现身，尚未攻击。", update_confirmed=True))
    return sid


def _form(client: TestClient, sid: str, selected: tuple[str, ...] = (TARGET_A, TARGET_B)) -> dict[str, str]:
    state = _state(client, sid)
    form = {"operator_id": KEEPER_ID, "expected_state_version": str(state.state_version),
            "starting_actor_id": "", "combat_selection_format": "individual-distances-v1"}
    for npc in selected:
        form[f"combat_npc__{npc}"] = "true"
    for index, actor in enumerate(state.participants, 1):
        if state.investigator_scenes.get(actor.actor_id, state.current_scene).scene_id != state.current_scene.scene_id:
            continue
        for number, npc in enumerate(dict.fromkeys((TARGET_A, TARGET_B, *selected)), 1):
            form[_distance(actor.actor_id, npc)] = str(index * 10 + number)
    return form


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_keeper_selects_two_opponents_with_independent_distances_and_default_dex_order(client: TestClient, count: int) -> None:
    sid = _setup(client, count)
    before = _state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper")
    assert f'name="combat_npc__{TARGET_A}"' in page.text and f'name="combat_npc__{TARGET_B}"' in page.text
    assert "逐对核对初始距离" in page.text
    response = client.post(f"/app/sessions/{sid}/keeper/combat/start", data=_form(client, sid))
    assert response.status_code == 200, response.text[:500]
    after = _state(client, sid)
    combat = after.combat_context
    assert combat.selected_npc_ids == [TARGET_A, TARGET_B]
    assert combat.current_actor_id == "investigator-1"
    assert [entry.dexterity for entry in combat.turn_order] == sorted([70 - 10 * index for index in range(count)] + [55, 45], reverse=True)
    assert combat.participant_npc_distance_feet == {f"investigator-{index}": {TARGET_A: index * 10 + 1, TARGET_B: index * 10 + 2} for index in range(1, count + 1)}
    assert after.character_states == before.character_states
    assert after.canonical_state == before.canonical_state
    assert after.scenario == before.scenario
    assert not combat.current_turn_action_recorded


def test_other_group_is_not_enrolled_or_given_the_opponents_or_private_positions(client: TestClient) -> None:
    sid = _setup(client, split=True)
    before = _state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=_form(client, sid)).status_code == 200
    combat = _state(client, sid).combat_context
    assert set(combat.participant_actor_ids) == {"investigator-1", "investigator-2", TARGET_A, TARGET_B}
    assert set(combat.participant_npc_distance_feet) == {"investigator-1", "investigator-2"}
    assert _state(client, sid).investigator_scenes == before.investigator_scenes
    for actor in ("investigator-3", "investigator-4"):
        view = client.get(f"/sessions/{sid}/state", params={"viewer_id": actor, "viewer_role": "investigator"}).json()
        assert view["combat_context"] is None
        assert "左侧守卫" not in str(view) and "右侧守卫" not in str(view)
        assert "KEEPER-ONLY" not in str(view)


@pytest.mark.parametrize("value", [None, "", "-1", "12001", "1.5", "bad", "1e2"])
def test_selected_pair_distance_is_required_and_invalid_setup_writes_nothing(client: TestClient, value: str | None) -> None:
    sid = _setup(client, 2)
    before = _state(client, sid)
    form = _form(client, sid)
    key = _distance("investigator-2", TARGET_B)
    if value is None:
        form.pop(key)
    else:
        form[key] = value
    response = client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form)
    assert response.status_code == 400
    assert "距离" in response.text
    assert _state(client, sid) == before


@pytest.mark.parametrize("selected", [(), (TARGET_B,)])
def test_unselected_opponents_and_their_unused_distances_are_not_applied(client: TestClient, selected: tuple[str, ...]) -> None:
    sid = _setup(client, 2)
    form = _form(client, sid, selected)
    form[_distance("investigator-1", TARGET_A)] = "not-used"
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 200
    combat = _state(client, sid).combat_context
    assert combat.selected_npc_ids == list(selected)
    assert all(set(distances) == set(selected) for distances in combat.participant_npc_distance_feet.values())


def test_stale_and_duplicate_start_do_not_replace_the_encounter(client: TestClient) -> None:
    sid = _setup(client, 2)
    form = _form(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 200
    saved = _state(client, sid)
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 409
    assert _state(client, sid) == saved
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _state(restarted, sid) == saved


@pytest.mark.parametrize("field,value", [("combat_npc__missing", "true"), (f"combat_npc__{TARGET_A}", "false"),
    ("combat_distance__unknown.pair", "10"), ("combat_selection_format", "future-format"), ("npc_actor_id", TARGET_A)])
def test_ambiguous_unknown_or_mixed_fields_fail_closed(client: TestClient, field: str, value: str) -> None:
    sid = _setup(client, 2)
    before = _state(client, sid)
    form = _form(client, sid)
    form[field] = value
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 400
    assert _state(client, sid) == before


def test_duplicate_encoded_form_fields_are_rejected_before_start(client: TestClient) -> None:
    sid = _setup(client, 2)
    before = _state(client, sid)
    pairs = list(_form(client, sid).items()) + [(f"combat_npc__{TARGET_A}", "true")]
    response = client.post(f"/app/sessions/{sid}/keeper/combat/start", content=urlencode(pairs),
                           headers={"content-type": "application/x-www-form-urlencoded"})
    assert response.status_code == 400 and _state(client, sid) == before


@pytest.mark.parametrize("distance", ["0", "12000"])
def test_distance_endpoints_are_kept_without_clamping(client: TestClient, distance: str) -> None:
    sid = _setup(client, 1)
    form = _form(client, sid, (TARGET_A,))
    form[_distance("investigator-1", TARGET_A)] = distance
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 200
    assert _state(client, sid).combat_context.participant_npc_distance_feet == {"investigator-1": {TARGET_A: int(distance)}}


def test_hidden_opponent_cannot_be_forged_into_the_selected_group(client: TestClient) -> None:
    sid = _setup(client, 2, introduce=(TARGET_A,))
    before = _state(client, sid)
    page = client.get(f"/app/sessions/{sid}/keeper").text
    assert f'name="combat_npc__{TARGET_B}"' not in page
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=_form(client, sid)).status_code == 400
    assert _state(client, sid) == before
    view = client.get(f"/sessions/{sid}/state", params={"viewer_id": "investigator-1", "viewer_role": "investigator"})
    assert "右侧守卫" not in str(view.json()) and "KEEPER-ONLY" not in str(view.json())


def test_wrong_operator_cannot_start_multi_opponent_encounter(client: TestClient) -> None:
    sid = _setup(client, 2)
    before = _state(client, sid)
    form = _form(client, sid)
    form["operator_id"] = "not-the-keeper"
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=form).status_code == 403
    assert _state(client, sid) == before


def test_pair_field_tokens_are_unambiguous_and_dynamic_labels_are_escaped() -> None:
    npc = 'npc__x.中文"<img src=x>'
    actor = "investigator__x.中文"
    label = '人物 <svg onload="bad()">'
    html = render_combat_start_selection([(npc, label)], [(actor, label)])
    assert escape(label) in html and label not in html
    assert f'name="{escape("combat_npc__" + npc, quote=True)}"' in html
    assert f'name="{_distance(actor, npc)}"' in html
    assert combat_distance_field("a__b", "c") != combat_distance_field("a", "b__c")
    assert combat_distance_field(actor, npc) == _distance(actor, npc)


@pytest.mark.parametrize("npc_count", [8, 9])
def test_multi_opponent_limit_is_enforced_as_one_atomic_start(client: TestClient, npc_count: int) -> None:
    selected = (TARGET_A, TARGET_B, *(f"npc.extra-{index}" for index in range(npc_count - 2)))
    sid = _setup(client, 1, introduce=selected, extra_npcs=npc_count - 2)
    before = _state(client, sid)
    response = client.post(f"/app/sessions/{sid}/keeper/combat/start", data=_form(client, sid, selected))
    if npc_count == 8:
        assert response.status_code == 200
        assert _state(client, sid).combat_context.selected_npc_ids == list(selected)
        assert len(_state(client, sid).combat_context.turn_order) == 9
    else:
        assert response.status_code == 400 and _state(client, sid) == before


@pytest.mark.parametrize("selected", [(TARGET_B,), (TARGET_A, TARGET_B)])
def test_player_does_not_implicitly_attack_first_of_multiple_opponents(client: TestClient, selected: tuple[str, ...]) -> None:
    sid = _setup(client, 2)
    assert client.post(f"/app/sessions/{sid}/keeper/combat/start", data=_form(client, sid, selected)).status_code == 200
    before = _state(client, sid)
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    selects = re.findall(r'<select name="target_npc_id"[^>]*>(.*?)</select>', page, re.S)
    assert selects
    for options in selects:
        assert options.startswith('<option value="" selected>请选择本次目标</option>') is (len(selected) > 1)
    response = client.post(f"/app/sessions/{sid}/investigator/investigator-1/npc-melee-attack", data={
        "expected_state_version": before.state_version, "target_npc_id": "", "melee_weapon_id": ""})
    assert response.status_code == 400 and _state(client, sid) == before


def test_firearm_and_aim_selectors_also_require_a_target_with_two_opponents(client: TestClient) -> None:
    sid, _ = _start_sweep_session(client)
    page = client.get(f"/app/sessions/{sid}/investigator/investigator-1").text
    selects = re.findall(r'<select name="target_npc_id"[^>]*>(.*?)</select>', page, re.S)
    assert len(selects) >= 4
    assert all(options.startswith('<option value="" selected>请选择本次目标</option>') for options in selects)
