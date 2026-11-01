from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from coc_runner.application.player_turn_resolution import inspect_player_turn
from coc_runner.domain.models import ViewerRole
from coc_runner.domain.scenario_examples import build_fog_harbor_bells_scenario
from coc_runner.main import create_app
from tests.helpers import make_participant
from tests.test_fog_harbor_multi_investigator_round import _create_session, _snapshot, _start, _submit


DOCK = "scene.fog_harbor_dock"
INN = "scene.fog_harbor_inn"
EXTERIOR = "scene.fog_harbor_bell_tower"
MECHANISM = "scene.fog_harbor_tower_mechanism"
CAVE = "scene.fog_harbor_tide_cave"
FOOTPRINTS = "clue.fog_harbor_footprints"
MESSAGE = "clue.fog_harbor_unsent_message"


def _move(client: TestClient, sid: str, keeper: str, actors: list[str], target: str) -> Any:
    return client.post(f"/app/sessions/{sid}/keeper/investigator-movement", data={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "target_scene_id": target, "reason": "走访已知公共地点，不进入受限内部。",
        "transition_confirmed": "true", **{f"move_actor__{actor}": "true" for actor in actors},
    }, follow_redirects=False)


def _resolve(
    client: TestClient, sid: str, keeper: str, source: str, clue: str,
    *, outcome: str = "shared_with_party", confirmed: bool = True,
) -> Any:
    return client.post(f"/app/sessions/{sid}/keeper/clues/{clue}/discovery-resolution", data={
        "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
        "source_player_action_id": source, "no_check_required_confirmed": "true",
        "no_check_reason": "对方自愿交出清楚可读的材料，Keeper 确认不需冒险或技能挑战。",
        "outcome": outcome, "result_narration": "先核对原件和来历，不把猜测当成确定结论。",
        "resolution_confirmed": "true" if confirmed else "false",
    }, follow_redirects=False)


def _source(client: TestClient, sid: str, actor: str) -> str:
    session = client.app.state.session_service.repository.get(sid)
    return next(action.action_id for action in inspect_player_turn(session).source_actions if action.actor_id == actor)


def test_public_leads_allow_two_groups_before_any_clue_or_override(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻", "许霁", "陆旻")
    _start(client, sid, keeper)
    before = _snapshot(client, sid)
    public = {scene["scene_id"] for scene in before["scenario"]["scenes"] if scene["revealed"]}
    assert public == {DOCK, INN, EXTERIOR}
    assert _move(client, sid, keeper, actors[:2], INN).status_code == 303
    assert _move(client, sid, keeper, actors[2:], EXTERIOR).status_code == 303
    after = _snapshot(client, sid)
    assert after["current_scene"] == before["current_scene"]
    assert {actor: scene["scene_id"] for actor, scene in after["investigator_scenes"].items()} == {
        actors[0]: INN, actors[1]: INN, actors[2]: EXTERIOR, actors[3]: EXTERIOR,
    }
    assert after["character_states"] == before["character_states"]
    assert after["scenario"]["clues"] == before["scenario"]["clues"]
    assert not after["progress_state"]["completed_beats"]
    assert not after["draft_actions"] and not after["reviewed_actions"]
    for actor in actors:
        view = client.app.state.session_service.get_session_view(
            sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR,
        ).model_dump_json()
        for clue in before["scenario"]["clues"]:
            assert clue["text"] not in view
        assert "他拒绝继续替搬运者校准钟声" not in view
        assert "阿岚" not in view


@pytest.mark.parametrize("target", [MECHANISM, CAVE])
def test_public_routes_do_not_bypass_hidden_interiors(client: TestClient, target: str) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻")
    _start(client, sid, keeper)
    before = _snapshot(client, sid)
    assert _move(client, sid, keeper, actors, target).status_code == 400
    assert _snapshot(client, sid) == before


@pytest.mark.parametrize("clue", [FOOTPRINTS, MESSAGE])
@pytest.mark.parametrize("players", [1, 4])
def test_either_confirmed_opening_lead_advances_without_consuming_peers(
    client: TestClient, clue: str, players: int,
) -> None:
    sid, keeper, actors = _create_session(client, *(f"调查员{i}" for i in range(players)))
    _start(client, sid, keeper)
    text = "我请知情人核对未送达的短信。" if clue == MESSAGE else "我沿码头检查潮湿脚印。"
    _submit(client, sid, actors[0], text)
    if players > 1:
        _submit(client, sid, actors[1], "我独立检查码头照明，等候自己的裁定。")
    source = _source(client, sid, actors[0])
    before = _snapshot(client, sid)
    # An unconfirmed Keeper form cannot unlock progress or disclose a clue.
    assert _resolve(client, sid, keeper, source, clue, confirmed=False).status_code == 400
    assert _snapshot(client, sid) == before
    assert _resolve(client, sid, keeper, source, clue).status_code == 303
    after = _snapshot(client, sid)
    assert "beat.fog_harbor_arrival" in after["progress_state"]["completed_beats"]
    other = MESSAGE if clue == FOOTPRINTS else FOOTPRINTS
    assert next(item for item in after["scenario"]["clues"] if item["clue_id"] == other)["status"] == "undiscovered"
    assert {scene["scene_id"] for scene in after["scenario"]["scenes"] if scene["revealed"]} == {DOCK, INN, EXTERIOR}
    remaining = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions
    assert {action.actor_id for action in remaining} == ({actors[1]} if players > 1 else set())
    assert after["current_scene"] == before["current_scene"]
    if clue == MESSAGE:
        assert "beat.fog_harbor_witness" in after["progress_state"]["completed_beats"]


def test_partial_opening_information_is_not_full_discovery(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻")
    _start(client, sid, keeper)
    _submit(client, sid, actors[0], "我请对方回忆短信去向，只获得了模糊的转交方向。")
    assert _resolve(client, sid, keeper, _source(client, sid, actors[0]), MESSAGE, outcome="partial_fail_forward").status_code == 303
    after = _snapshot(client, sid)
    assert "beat.fog_harbor_arrival" not in after["progress_state"]["completed_beats"]
    clue = next(item for item in after["scenario"]["clues"] if item["clue_id"] == MESSAGE)
    assert clue["status"] == "partially_understood"
    for actor in actors:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert clue["text"] not in view
    assert "beat.fog_harbor_witness" not in after["progress_state"]["completed_beats"]
    assert not any(scene["revealed"] for scene in after["scenario"]["scenes"] if scene["scene_id"] in {MECHANISM, CAVE})


def test_private_first_lead_does_not_publish_original_text_or_ownership(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻", "许霁", "陆旻")
    _start(client, sid, keeper)
    before = _snapshot(client, sid)
    result = client.post(f"/app/sessions/{sid}/investigator/{actors[0]}/action", data={
        "expected_state_version": before["state_version"], "action_text": "私密短信线索申请-518。",
        "private_action": "true",
    }, follow_redirects=False)
    assert result.status_code == 303
    assert _resolve(client, sid, keeper, _source(client, sid, actors[0]), MESSAGE,
                    outcome="private_to_investigator").status_code == 303
    after = _snapshot(client, sid)
    clue = next(item for item in after["scenario"]["clues"] if item["clue_id"] == MESSAGE)
    assert clue["visible_to"] == [actors[0]]
    assert "beat.fog_harbor_arrival" in after["progress_state"]["completed_beats"]
    for actor in actors[1:]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert clue["text"] not in view and "私密短信线索申请-518" not in view
        assert MESSAGE not in after["character_states"][actor]["clue_ids"]
    assert after["current_scene"] == before["current_scene"]


def test_witness_first_in_split_party_keeps_message_with_original_local_group(client: TestClient) -> None:
    sid, keeper, actors = _create_session(client, "林澈", "顾闻", "许霁", "陆旻")
    _start(client, sid, keeper)
    assert _move(client, sid, keeper, actors[1:3], INN).status_code == 303
    assert _move(client, sid, keeper, [actors[0], actors[3]], EXTERIOR).status_code == 303
    _submit(client, sid, actors[1], "我在旅店请阿岚取来短信核对日期。")
    _submit(client, sid, actors[0], "我在钟楼外观察后门，没有进入内部。")
    before = _snapshot(client, sid)
    assert _resolve(client, sid, keeper, _source(client, sid, actors[1]), MESSAGE,
                    outcome="shared_with_original_group").status_code == 303
    after = _snapshot(client, sid)
    message = next(clue for clue in after["scenario"]["clues"] if clue["clue_id"] == MESSAGE)
    assert set(message["visible_to"]) == set(actors[1:3])
    assert "beat.fog_harbor_witness" in after["progress_state"]["completed_beats"]
    assert after["current_scene"] == before["current_scene"]
    assert after["investigator_scenes"] == before["investigator_scenes"]
    for actor in [actors[0], actors[3]]:
        view = client.app.state.session_service.get_session_view(sid, viewer_id=actor, viewer_role=ViewerRole.INVESTIGATOR).model_dump_json()
        assert message["text"] not in view
    remaining = inspect_player_turn(client.app.state.session_service.repository.get(sid)).source_actions
    assert {action.actor_id for action in remaining} == {actors[0]}


def test_template_update_never_silently_rewrites_existing_archived_scenario(client: TestClient) -> None:
    old = build_fog_harbor_bells_scenario().model_dump(mode="json")
    for scene in old["scenes"]:
        if scene["scene_id"] in {INN, EXTERIOR}:
            scene["revealed"] = False
    old["beats"][0]["complete_conditions"] = {"clue_discovered": {"clue_id": FOOTPRINTS}}
    for beat, suffix in zip(old["beats"][2:], ["missing_ledger_page", "tide_mechanism", "cave_signal", "smuggling_manifest"]):
        beat["complete_conditions"] = {"clue_discovered": {"clue_id": "clue.fog_harbor_" + suffix}}
    started = client.post("/sessions/start", json={
        "keeper_id": "legacy-keeper", "keeper_name": "旧存档主持人", "scenario": old,
        "participants": [make_participant("investigator-1", "旧存档调查员")],
    })
    assert started.status_code == 201
    sid = started.json()["session_id"]
    before = _snapshot(client, sid)
    assert before["scenario"]["beats"][0]["complete_conditions"]["clue_discovered"]["clue_id"] == FOOTPRINTS
    assert before["scenario"]["beats"][0]["complete_conditions"]["any_of"] == []
    with TestClient(create_app(client.app.state.settings.model_copy(deep=True))) as restarted:
        assert _snapshot(restarted, sid) == before
        assert restarted.app.state.session_service.repository.get(sid).scenario.scenes[1].revealed is False


@pytest.mark.parametrize("rounds,clue_suffix,beat_suffix,objective_suffix", [
    (2, "missing_ledger_page", "contradiction", "connect_evidence"),
    (3, "tide_mechanism", "tower_mechanism", "decode_mechanism"),
    (4, "cave_signal", "rescue", "rescue_lin"),
    (5, "smuggling_manifest", "smuggling_evidence", "secure_evidence"),
])
def test_partial_later_evidence_requires_actual_follow_up_before_plot_completion(
    client: TestClient, rounds: int, clue_suffix: str, beat_suffix: str, objective_suffix: str,
) -> None:
    from tests.test_keeper_supervised_scenario_resolution import (
        _create_session as create_resolution, _start_session, _play_round, _confirm_fog_harbor_rescue,
    )

    sid, keeper, actor = create_resolution(client)
    _start_session(client, sid, keeper)
    actions = ["我检查码头潮湿脚印。", "我核对旅店未寄出的短信。", "我检查第三夜账册缺页。",
               "我检查钟楼铜销、钢索和退潮刻度。", "我抵达潮洞核对三短一长信号。"]
    for text in actions[:rounds]:
        _play_round(client, session_id=sid, keeper_id=keeper, investigator_id=actor, action_text=text)
    if rounds in {3, 4}:
        moved = client.post(f"/app/sessions/{sid}/keeper/scene-transition", data={
            "operator_id": keeper, "expected_state_version": _snapshot(client, sid)["state_version"],
            "target_scene_id": MECHANISM if rounds == 3 else CAVE,
            "reason": "取得前序证据后明确前往已开放地点核验，不从别处提前领取线索。",
            "transition_confirmed": "true",
        }, follow_redirects=False)
        assert moved.status_code == 303
    if rounds == 5:
        _confirm_fog_harbor_rescue(client, session_id=sid, keeper_id=keeper)
    clue = "clue.fog_harbor_" + clue_suffix
    beat = "beat.fog_harbor_" + beat_suffix
    objective = "objective.fog_harbor." + objective_suffix
    _submit(client, sid, actor, "我先记录仍然模糊的字迹或现象，明确哪些事实尚未得到核验。")
    assert _resolve(client, sid, keeper, _source(client, sid, actor), clue, outcome="partial_fail_forward").status_code == 303
    partial = _snapshot(client, sid)
    objective_text = next(o["text"] for scene in partial["scenario"]["scenes"]
                          for o in scene["scene_objectives"] if o["objective_id"] == objective)
    assert next(c for c in partial["scenario"]["clues"] if c["clue_id"] == clue)["status"] == "partially_understood"
    assert beat not in partial["progress_state"]["completed_beats"]
    assert objective_text not in partial["progress_state"]["completed_objectives"]
    if rounds == 4:
        rejected = client.post(f"/sessions/{sid}/keeper/narration", json={
            "operator_id": keeper, "expected_state_version": partial["state_version"],
            "narration_text": "只有模糊求救方向，不能在未核对实际位置时当作完成救援。",
            "visibility_scope": "public", "narration_confirmed": True,
            "confirmed_beat_id": beat, "beat_outcome_confirmed": True,
        })
        assert rejected.status_code in {400, 409}
        assert _snapshot(client, sid) == partial
    # The hint preserves the opportunity: a new, explicitly reviewed source can finish it.
    _submit(client, sid, actor, "我改用另一条可达路径，请知情人指认原件，并逐项交叉核验先前不清楚的内容。")
    source = _source(client, sid, actor)
    before = _snapshot(client, sid)
    assert _resolve(client, sid, keeper, source, clue, confirmed=False).status_code == 400
    assert _snapshot(client, sid) == before
    assert _resolve(client, sid, keeper, source, clue).status_code == 303
    if rounds == 4:
        assert beat not in _snapshot(client, sid)["progress_state"]["completed_beats"]
        _confirm_fog_harbor_rescue(client, session_id=sid, keeper_id=keeper)
    after = _snapshot(client, sid)
    assert beat in after["progress_state"]["completed_beats"]
    assert objective_text in after["progress_state"]["completed_objectives"]
    for actor_id, character in before["character_states"].items():
        unchanged = lambda value: {key: item for key, item in value.items() if key not in {"clue_ids", "last_updated_at"}}
        assert unchanged(after["character_states"][actor_id]) == unchanged(character)
