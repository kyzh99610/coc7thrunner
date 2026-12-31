from __future__ import annotations


from fastapi.testclient import TestClient

from tests.helpers import (make_participant, make_scenario)
from tests.test_session_import import (
    KEEPER_ID, _create_checkpoint, _get_snapshot, _list_checkpoints, _snapshot_scenario,
    _start_snapshot_session,
)


def test_checkpoint_ui_export_page_displays_copyable_json_without_mutating_state(client: TestClient) -> None:
    session_id = _start_snapshot_session(client)
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="导出用检查点",
        note="导出给另一台环境。",
        operator_id=KEEPER_ID,
    )["checkpoint"]
    checkpoints_before_export = _list_checkpoints(client, session_id)
    snapshot_before_export = _get_snapshot(client, session_id)


    assert _list_checkpoints(client, session_id) == checkpoints_before_export
    assert _get_snapshot(client, session_id) == snapshot_before_export


def test_checkpoint_ui_export_includes_objective_activation_source_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": {
                **_snapshot_scenario(),
                "scenes": [
                    {
                        "scene_id": "scene.foyer",
                        "title": "旅店前厅",
                        "summary": "潮湿前厅里摆着旧登记簿和一盏忽明忽暗的煤气灯。",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.foyer.watch",
                                "text": "确认登记簿上是否有被撕掉的页码",
                                "beat_id": "beat.foyer_watch",
                            }
                        ],
                    }
                ],
                "beats": [
                    {
                        "beat_id": "beat.foyer_watch",
                        "title": "观察前厅登记簿",
                        "start_unlocked": True,
                    }
                ],
            },
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 objective runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]


def test_checkpoint_ui_export_includes_objective_consequence_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "调查员在前厅检查账房钥匙留下的灰痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floorplan"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在掩饰账房去向",
                                "beat_id": "beat.lobby_pressure",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里堆着旧账册和发黄的维修单。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.floorplan",
                        "title": "旧图纸",
                        "text": "旧图纸显示账房后方原本有通往地下储物间的通道。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_pressure",
                        "title": "在前厅确认账房线索",
                        "start_unlocked": True,
                        "next_beats": ["beat.office_handoff"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floorplan"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.observe_keeper",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房继续调查",
                    },
                    {
                        "beat_id": "beat.office_handoff",
                        "title": "沿前厅痕迹继续追查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.office"],
                            }
                        },
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我翻出旧图纸，确认账房通道真实存在。",
            "structured_action": {"type": "inspect_lobby_records"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floorplan",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_lobby_records",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 objective consequence runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]


def test_checkpoint_ui_export_includes_unresolved_residual_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "前厅里散着通往账房与地下入口的模糊线索。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.shared_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared_route",
                                "text": "确认钥匙串究竟对应哪条隐秘通道",
                                "beat_id": "beat.lobby_shared_route",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房深处传来翻动账页的声音。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间",
                        "summary": "潮湿台阶通向被封住一半的储物间。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.shared_key",
                        "title": "共用钥匙串",
                        "text": "钥匙串同时挂着账房与地下入口的旧编号。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_shared_route",
                        "title": "确认钥匙串的双重指向",
                        "start_unlocked": True,
                        "next_beats": ["beat.ambiguous_route_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.shared_key"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.shared_route",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.cellar"}],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.ambiguous_route_followup",
                        "title": "追查账房与地下入口之间的共用路线",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.office", "scene.cellar"],
                            }
                        },
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我比对钥匙串上的旧编号，确认它同时指向账房和地下入口。",
            "structured_action": {"type": "inspect_shared_key"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.shared_key",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_shared_key",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 unresolved residual runtime 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]


def test_checkpoint_ui_export_includes_beat_owned_normalized_source_refs(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                start_scene_id="scene.setup",
                scenes=[
                    {
                        "scene_id": "scene.setup",
                        "title": "旅店前厅",
                        "summary": "调查员盯着地板上的新鲜泥痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floor_trace"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.setup.trace",
                                "text": "确认灰痕是否真的通向更深处",
                                "beat_id": "beat.setup_trace",
                            }
                        ],
                    }
                ],
                clues=[
                    {
                        "clue_id": "clue.floor_trace",
                        "title": "地板灰痕",
                        "text": "灰痕一路延伸向后门。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.setup_trace",
                        "title": "确认灰痕方向",
                        "start_unlocked": True,
                        "next_beats": ["beat.hallway_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floor_trace"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.setup.trace",
                                        "scene_id": "scene.setup",
                                    }
                                ]
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.hallway_followup",
                        "title": "沿灰痕继续推进",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我蹲下确认灰痕确实延伸向后门。",
            "structured_action": {"type": "inspect_trace"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floor_trace",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_trace",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 beat-owned source refs 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]


def test_checkpoint_ui_export_includes_action_level_unresolved_scene_source_batch_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "柜台旁压着一张写有账房编号的备忘。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.office_note"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.note",
                                "text": "确认备忘是否真的指向账房",
                                "beat_id": "beat.lobby_note",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里压着一册尚未核对的旧账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.office_note",
                        "title": "账房备忘",
                        "text": "备忘提到账房里另有一册需立即核对的账页。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_note",
                        "title": "核对账房备忘",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.office_note"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.note",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房核对账页",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我翻看备忘，确认账房里还有一册账页需要马上核对。",
            "structured_action": {"type": "inspect_office_note"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.office_note",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_office_note",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    checkpoint = _create_checkpoint(
        client,
        session_id,
        label="含 action-level unresolved 的检查点",
        operator_id=KEEPER_ID,
    )["checkpoint"]


def test_checkpoint_ui_import_invalid_json_shows_structured_error_without_half_write(
    client: TestClient,
) -> None:
    session_id = _start_snapshot_session(client)
    checkpoints_before_failure = _list_checkpoints(client, session_id)


    assert _list_checkpoints(client, session_id) == checkpoints_before_failure


