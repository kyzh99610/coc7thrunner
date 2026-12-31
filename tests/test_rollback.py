from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from tests.helpers import (make_participant, make_scenario)


def _start_session(client: TestClient) -> str:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    return start_response.json()["session_id"]


def _get_snapshot(client: TestClient, session_id: str) -> dict:
    snapshot_response = client.get(f"/sessions/{session_id}/snapshot")
    assert snapshot_response.status_code == 200
    return snapshot_response.json()


def test_session_rollback_restores_prior_snapshot(client: TestClient) -> None:
    session_id = _start_session(client)

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我检查地板上的泥脚印。",
            "structured_action": {"type": "investigate", "target": "muddy_footprints"},
        },
    )
    assert action_response.status_code == 202
    assert action_response.json()["state_version"] == 2

    state_after_action = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200
    assert rollback_response.json()["state_version"] == 3

    state_response = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )
    visible_events = state_response.json()["visible_events"]
    texts = [event["text"] for event in visible_events]

    assert "我检查地板上的泥脚印。" not in texts
    assert any("回到第 1 步" in text for text in texts)


def test_rollback_restores_canonical_runtime_state(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.setup",
                scenes=[
                    {
                        "scene_id": "scene.setup",
                        "title": "旅店前厅",
                        "summary": "调查员刚进入旅店前厅。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floor_trace"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.setup.trace",
                                "text": "确认灰痕是否真的通向走廊",
                                "beat_id": "beat.setup_trace",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.hallway",
                        "title": "旅店走廊",
                        "summary": "走廊尽头有一盏昏黄壁灯。",
                        "phase": "investigation",
                        "linked_clue_ids": ["clue.floor_trace"],
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.floor_trace",
                        "title": "地板灰痕",
                        "text": "灰痕沿着前厅延伸到走廊。",
                        "visibility_scope": "kp_only",
                    }
                ],
                npcs=[
                    {
                        "npc_id": "npc.innkeeper",
                        "name": "秦老板",
                        "role": "旅店老板",
                        "initial_attitude": "guarded",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.setup_trace",
                        "title": "确认灰痕通向走廊",
                        "start_unlocked": True,
                        "next_beats": ["beat.hallway_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floor_trace"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.hallway"}],
                                "npc_attitude_updates": [
                                    {
                                        "npc_id": "npc.innkeeper",
                                        "attitude": "defensive",
                                        "note": "老板开始回避走廊和储物间的问题。",
                                    }
                                ],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.setup.trace",
                                        "scene_id": "scene.setup",
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.hallway_followup",
                        "title": "继续沿走廊深入调查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.hallway"],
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
            "action_text": "我顺着灰痕走向旅店走廊。",
            "structured_action": {"type": "follow_trace"},
            "effects": {
                "scene_transitions": [
                    {
                        "scene_id": "scene.hallway",
                        "title": "旅店走廊",
                        "summary": "调查员顺着灰痕推进到走廊。",
                        "phase": "investigation",
                        "required_current_phase": "setup",
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floor_trace",
                        "status": "shared_with_party",
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "follow_trace",
                        "share_with_party": True,
                    }
                ],
            },
        },
    )
    assert action_response.status_code == 202

    snapshot_after_action = _get_snapshot(client, session_id)
    assert snapshot_after_action["canonical_state"]["active_scene_id"] == "scene.hallway"
    assert snapshot_after_action["canonical_state"]["active_beat_id"] == "beat.hallway_followup"
    assert snapshot_after_action["canonical_state"]["completed_beat_ids"] == ["beat.setup_trace"]
    assert snapshot_after_action["canonical_state"]["clue_runtime"]["clue.floor_trace"]["discovered"] is True
    assert snapshot_after_action["canonical_state"]["scene_gate_runtime"]["scene.hallway"]["status"] == "completed"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["status"] == "completed"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["activation_source"] == "imported_scaffold"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["completion_source"] == "beat_consequence"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["consequence_source"] == "beat_consequence"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["attribution_mode"] == "objective_scoped"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.hallway",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        }
    ]
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["linked_next_beat_refs"] == []
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["next_beat_attribution_mode"] is None
    assert snapshot_after_action["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.hallway"]["residual_beat_refs"] == ["beat.hallway_followup"]
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.hallway"]["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        }
    ]
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.hallway"]["ownership_mode"] == "scene_gate_owned"
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.hallway"]["residual_source"] == "scene_transition"
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["applied_by_action_id"] is not None
    assert snapshot_after_action["canonical_state"]["objective_runtime"]["objective.setup.trace"]["applied_at_version"] == 2
    assert snapshot_after_action["canonical_state"]["npc_runtime"]["npc.innkeeper"]["stance"] == "defensive"

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback["canonical_state"]["active_scene_id"] == "scene.setup"
    assert snapshot_after_rollback["canonical_state"]["active_beat_id"] == "beat.setup_trace"
    assert snapshot_after_rollback["canonical_state"]["completed_beat_ids"] == []
    assert snapshot_after_rollback["canonical_state"]["clue_runtime"]["clue.floor_trace"]["discovered"] is False
    assert snapshot_after_rollback["canonical_state"]["scene_gate_runtime"]["scene.hallway"]["status"] == "locked"
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["status"] == "active"
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["activation_source"] == "imported_scaffold"
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["consequence_source"] is None
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["attribution_mode"] is None
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["normalized_source_refs"] == []
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["linked_next_beat_refs"] == []
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["next_beat_attribution_mode"] is None
    assert snapshot_after_rollback["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["applied_by_action_id"] is None
    assert snapshot_after_rollback["canonical_state"]["objective_runtime"]["objective.setup.trace"]["applied_at_version"] is None
    assert snapshot_after_rollback["canonical_state"]["npc_runtime"]["npc.innkeeper"]["stance"] == "guarded"


def test_rollback_restores_unresolved_residual_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.lobby",
                scenes=[
                    {
                        "scene_id": "scene.lobby",
                        "title": "旅店前厅",
                        "summary": "前厅里散着通往账房和地下入口的模糊痕迹。",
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
                        "summary": "潮湿台阶通向下方的黑暗门洞。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.shared_key",
                        "title": "共用钥匙串",
                        "text": "旧钥匙串同时刻着账房和地下门洞的编号。",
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
            "action_text": "我比对钥匙串上的旧编号，发现它同时对应账房和地下入口。",
            "structured_action": {"type": "inspect_shared_key"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.shared_key",
                        "status": "shared_with_party",
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_shared_key",
                        "share_with_party": True,
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202

    snapshot_after_action = _get_snapshot(client, session_id)
    unresolved_runtime = next(
        runtime
        for runtime in snapshot_after_action["canonical_state"]["unresolved_residual_runtime"].values()
        if runtime["unresolved_mode"] == "mixed_scene_gate_beat_overlap"
    )
    assert unresolved_runtime["source_beat_ids"] == ["beat.lobby_shared_route"]
    assert unresolved_runtime["residual_beat_refs"] == ["beat.ambiguous_route_followup"]
    assert unresolved_runtime["unresolved_scope"] == "beat_follow_up"
    assert snapshot_after_action["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"] == {}

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback["canonical_state"]["unresolved_residual_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_rollback_restores_action_level_unresolved_scene_source_batch_runtime(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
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
                        "summary": "账房里堆着尚未核对的旧账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.office_note",
                        "title": "账房备忘",
                        "text": "备忘提到必须立刻去账房核对另一册账页。",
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
            "action_text": "我翻看备忘，确认账房里另有一册账页需要马上核对。",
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

    snapshot_after_action = _get_snapshot(client, session_id)
    unresolved_runtime = next(
        runtime
        for runtime in snapshot_after_action["canonical_state"]["unresolved_residual_runtime"].values()
        if runtime["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_runtime["source_beat_ids"] == ["beat.lobby_note"]
    assert unresolved_runtime["residual_scene_refs"] == ["scene.office"]
    assert unresolved_runtime["residual_gate_refs"] == ["scene.office"]
    assert unresolved_runtime["residual_beat_refs"] == ["beat.office_records"]
    assert unresolved_runtime["unresolved_scope"] == "action_level"
    assert unresolved_runtime["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_runtime["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
        },
    ]
    assert snapshot_after_action["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"] == {}

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback["canonical_state"]["unresolved_residual_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_rollback_restores_beat_owned_normalized_source_refs(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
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

    snapshot_after_action = _get_snapshot(client, session_id)
    keeper_state_after_action = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    beat_owned_runtime = snapshot_after_action["canonical_state"]["beat_owned_fallback_runtime"][
        "beat.setup_trace"
    ]
    assert beat_owned_runtime["follow_up_beat_refs"] == ["beat.hallway_followup"]
    assert beat_owned_runtime["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert beat_owned_runtime["ownership_mode"] == "default_next_beat_progression"
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_after_action["canonical_state"]["unresolved_residual_runtime"] == {}

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    snapshot_after_rollback = _get_snapshot(client, session_id)
    keeper_state_after_rollback = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert snapshot_after_rollback["canonical_state"]["active_beat_id"] == "beat.setup_trace"
    assert snapshot_after_rollback["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_after_rollback["canonical_state"]["unresolved_residual_runtime"] == {}


def test_rollback_missing_session_returns_structured_404_with_language_override(
    client: TestClient,
) -> None:
    zh_response = client.post(
        "/sessions/missing-rollback/rollback",
        json={"target_version": 1},
    )
    assert zh_response.status_code == 404
    assert zh_response.json()["detail"] == {
        "code": "rollback_session_not_found",
        "message": "没有找到这个团",
        "session_id": "missing-rollback",
        "target_version": 1,
        "scope": "rollback_session",
    }

    en_response = client.post(
        "/sessions/missing-rollback/rollback",
        json={"target_version": 1, "language_preference": "en-US"},
    )
    assert en_response.status_code == 404
    assert en_response.json()["detail"] == {
        "code": "rollback_session_not_found",
        "message": "Session missing-rollback was not found",
        "session_id": "missing-rollback",
        "target_version": 1,
        "scope": "rollback_session",
    }


def test_rollback_missing_snapshot_returns_structured_400_without_mutating_session(
    client: TestClient,
) -> None:
    session_id = _start_session(client)
    snapshot_before_rollback = _get_snapshot(client, session_id)

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 99},
    )

    assert rollback_response.status_code == 400
    assert rollback_response.json()["detail"] == {
        "code": "rollback_snapshot_not_found",
        "message": "没有找到第 99 步的存档",
        "session_id": session_id,
        "target_version": 99,
        "scope": "rollback_target",
    }
    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback == snapshot_before_rollback


def test_rollback_state_conflict_returns_structured_409_without_mutating_session(
    client: TestClient,
    monkeypatch,
) -> None:
    session_id = _start_session(client)
    snapshot_before_rollback = _get_snapshot(client, session_id)
    repository = client.app.state.session_service.repository

    def _conflicting_rollback(
        session_id: str,
        *,
        target_version: int,
        event_text: str,
    ) -> None:
        raise ConflictError("本局状态版本冲突，请重新加载后再试")

    monkeypatch.setattr(repository, "rollback", _conflicting_rollback, raising=False)

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )

    assert rollback_response.status_code == 409
    assert rollback_response.json()["detail"] == {
        "code": "rollback_state_conflict",
        "message": "本局状态版本冲突，请重新加载后再试",
        "session_id": session_id,
        "target_version": 1,
        "scope": "rollback_state",
    }
    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback == snapshot_before_rollback
