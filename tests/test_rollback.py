from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from tests.helpers import (
    build_keeper_relation_keys,
    build_keeper_relation_related_keys,
    build_keeper_owning_entity_membership_map,
    build_keeper_owning_entity_membership_lookup_map,
    build_keeper_source_index_map,
    build_keeper_source_bucket_map,
    build_keeper_source_entity_edge_map,
    build_keeper_source_entity_edge_projection,
    build_keeper_source_entry_relation_keys,
    build_keeper_source_entry_typed_relation_group_key_alias,
    build_keeper_source_entry_typed_relation_group_map,
    build_keeper_source_entry_typed_relation_group_projection,
    build_keeper_source_entry_typed_relation_key_aliases,
    build_keeper_source_entry_relation_map,
    build_keeper_source_entry_relation_projection,
    build_keeper_source_entry_map,
    build_keeper_typed_relation_group_coverage_map,
    build_keeper_typed_relation_group_coverage_keys,
    build_keeper_typed_relation_group_coverage_projection,
    build_keeper_typed_relation_group_keys,
    build_keeper_typed_coverage_group_keys,
    build_keeper_typed_coverage_group_owner_coverage_map,
    build_keeper_typed_coverage_group_owner_coverage_projection,
    keeper_source_entry_coverage_refs_are_consistent,
    keeper_typed_coverage_group_owner_coverages_are_consistent,
    keeper_typed_relation_group_coverage_owner_refs_are_consistent,
    make_keeper_source_bucket_key,
    make_keeper_source_entry_key,
    make_keeper_owning_entity_membership_key,
    make_participant,
    make_scenario,
)


def _start_session(client: TestClient) -> str:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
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
    snapshot_after_action = state_after_action["canonical_projection"][
        "keeper_operator_turn_snapshot"
    ]
    assert snapshot_after_action["state_version"] == 2
    assert snapshot_after_action["can_rollback"] is True
    assert snapshot_after_action["rollback_target_version_candidates"] == [1]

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
    snapshot_after_rollback = state_response.json()["canonical_projection"][
        "keeper_operator_turn_snapshot"
    ]

    assert "我检查地板上的泥脚印。" not in texts
    assert any("回滚到版本 1" in text for text in texts)
    assert snapshot_after_rollback["state_version"] == 3
    assert snapshot_after_rollback["latest_event_summary"] != (
        snapshot_after_action["latest_event_summary"]
    )


def test_rollback_restores_canonical_runtime_state(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "KP",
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
            "keeper_name": "KP",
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
            "keeper_name": "KP",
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
            "keeper_name": "KP",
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
    rollback_entry_key = make_keeper_source_entry_key(
        owning_layer="beat_owned_fallback",
        owning_entity_id="beat.setup_trace",
        source_ref_id="beat.hallway_followup",
        source_ref_kind="beat_ref",
        source_ref_origin="beat_owned_follow_up",
        target_kind="beat",
        ownership_status="owned",
        visibility_hint="target_unknown",
        applied_by_action_id=beat_owned_runtime["applied_by_action_id"],
        applied_at_version=beat_owned_runtime["applied_at_version"],
    )
    assert snapshot_after_action["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_after_action["canonical_state"]["unresolved_residual_runtime"] == {}
    assert keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"] == {
        "entries": [
            {
                "source_ref_id": "beat.hallway_followup",
                "source_ref_kind": "beat_ref",
                "source_ref_origin": "beat_owned_follow_up",
                "target_kind": "beat",
                "ownership_status": "owned",
                "visibility_hint": "target_unknown",
                "owning_layer": "beat_owned_fallback",
                "owning_entity_id": "beat.setup_trace",
            "applied_by_action_id": beat_owned_runtime["applied_by_action_id"],
            "applied_at_version": beat_owned_runtime["applied_at_version"],
            "source_index_key": rollback_entry_key,
            "entry_key": rollback_entry_key,
            "bucket_keys": [
                make_keeper_source_bucket_key(
                    source_ref_id="beat.hallway_followup",
                    source_ref_kind="beat_ref",
                )
            ],
            "membership_keys": [
                make_keeper_owning_entity_membership_key(
                    owning_layer="beat_owned_fallback",
                    owning_entity_id="beat.setup_trace",
                )
            ],
            "edge_keys": [
                "=>".join(
                    [
                        make_keeper_source_bucket_key(
                            source_ref_id="beat.hallway_followup",
                            source_ref_kind="beat_ref",
                        ),
                        make_keeper_owning_entity_membership_key(
                            owning_layer="beat_owned_fallback",
                            owning_entity_id="beat.setup_trace",
                        ),
                    ]
                )
            ],
            "relation_keys": build_keeper_source_entry_relation_keys(
                source_index_key=rollback_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.hallway_followup",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="beat_owned_fallback",
                        owning_entity_id="beat.setup_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.hallway_followup",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="beat_owned_fallback",
                                owning_entity_id="beat.setup_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_key_aliases(
                source_index_key=rollback_entry_key,
                bucket_keys=[
                    make_keeper_source_bucket_key(
                        source_ref_id="beat.hallway_followup",
                        source_ref_kind="beat_ref",
                    )
                ],
                membership_keys=[
                    make_keeper_owning_entity_membership_key(
                        owning_layer="beat_owned_fallback",
                        owning_entity_id="beat.setup_trace",
                    )
                ],
                edge_keys=[
                    "=>".join(
                        [
                            make_keeper_source_bucket_key(
                                source_ref_id="beat.hallway_followup",
                                source_ref_kind="beat_ref",
                            ),
                            make_keeper_owning_entity_membership_key(
                                owning_layer="beat_owned_fallback",
                                owning_entity_id="beat.setup_trace",
                            ),
                        ]
                    )
                ],
            ),
            **build_keeper_source_entry_typed_relation_group_key_alias(
                source_index_key=rollback_entry_key,
            ),
        }
    ]
    }
    assert keeper_state_after_action["canonical_projection"]["keeper_consequence_source_entry_map"] == {
        "entries_by_key": build_keeper_source_entry_map(
            keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        )
    }
    keeper_source_index_map = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_index_map"
    ]
    assert keeper_source_index_map == {
        "entries_by_key": build_keeper_source_index_map(
            keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        )
    }
    assert all(
        entry["source_index_key"] == entry["entry_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    assert keeper_state_after_action["canonical_projection"][
        "keeper_owning_entity_consequence_memberships"
    ] == build_keeper_owning_entity_membership_map(
        keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    keeper_membership_map = keeper_state_after_action["canonical_projection"][
        "keeper_owning_entity_consequence_membership_map"
    ]
    assert keeper_membership_map == build_keeper_owning_entity_membership_lookup_map(
        keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    beat_membership_key = make_keeper_owning_entity_membership_key(
        owning_layer="beat_owned_fallback",
        owning_entity_id="beat.setup_trace",
    )
    rollback_bucket_key = make_keeper_source_bucket_key(
        source_ref_id="beat.hallway_followup",
        source_ref_kind="beat_ref",
    )
    assert keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"] == {
        "buckets": [
            {
                "bucket_key": rollback_bucket_key,
                "source_ref_id": "beat.hallway_followup",
                "source_ref_kind": "beat_ref",
                "source_ref_origins": ["beat_owned_follow_up"],
                "target_kinds": ["beat"],
                "entry_count": 1,
                "layer_memberships": ["beat_owned_fallback"],
                "owning_entity_refs": ["beat.setup_trace"],
                "ownership_statuses": ["owned"],
                "visibility_hints": ["target_unknown"],
                "applied_action_ids": [beat_owned_runtime["applied_by_action_id"]],
                "applied_versions": [beat_owned_runtime["applied_at_version"]],
                "flat_entry_keys": [rollback_entry_key],
                "source_index_keys": [rollback_entry_key],
                "relation_keys": build_keeper_relation_keys(
                    source_index_keys=[rollback_entry_key],
                    relation_kind="bucket",
                    related_key=rollback_bucket_key,
                ),
                "typed_relation_group_keys": build_keeper_typed_relation_group_keys(
                    source_index_keys=[rollback_entry_key],
                ),
                "typed_coverage_group_keys": build_keeper_typed_coverage_group_keys(
                    source_index_keys=[rollback_entry_key],
                ),
                "typed_coverage_group_owner_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=rollback_bucket_key,
                    )
                ),
                "typed_relation_group_coverage_keys": (
                    build_keeper_typed_relation_group_coverage_keys(
                        coverage_kind="bucket",
                        owner_key=rollback_bucket_key,
                    )
                ),
                "owning_entity_membership_keys": [beat_membership_key],
            }
        ]
    }
    keeper_source_bucket_map = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_bucket_map"
    ]
    assert keeper_source_bucket_map == {
        "buckets_by_key": build_keeper_source_bucket_map(
            keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        )
    }
    keeper_source_entity_edges = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_entity_edges"
    ]
    assert keeper_source_entity_edges == build_keeper_source_entity_edge_projection(
        buckets=keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"],
        memberships_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_memberships"
        ]["memberships_by_key"],
        entries_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_map"
        ]["entries_by_key"],
    )
    keeper_source_entity_edge_map = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_entity_edge_map"
    ]
    assert keeper_source_entity_edge_map == {
        "edges_by_key": build_keeper_source_entity_edge_map(keeper_source_entity_edges["edges"])
    }
    keeper_source_entry_relations = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_entry_relations"
    ]
    assert keeper_source_entry_relations == build_keeper_source_entry_relation_projection(
        keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    keeper_source_entry_relation_map = keeper_state_after_action["canonical_projection"][
        "keeper_consequence_source_entry_relation_map"
    ]
    assert keeper_source_entry_relation_map == {
        "relations_by_key": build_keeper_source_entry_relation_map(
            keeper_source_entry_relations["relations"]
        )
    }
    keeper_source_entry_typed_relation_groups = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_source_entry_typed_relation_groups"]
    assert keeper_source_entry_typed_relation_groups == (
        build_keeper_source_entry_typed_relation_group_projection(
            keeper_state_after_action["canonical_projection"][
                "keeper_consequence_source_index"
            ]["entries"],
            coverages_by_key=keeper_state_after_action["canonical_projection"][
                "keeper_consequence_typed_relation_group_coverage_map"
            ]["coverages_by_key"],
        )
    )
    keeper_source_entry_typed_relation_group_map = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_source_entry_typed_relation_group_map"]
    assert keeper_source_entry_typed_relation_group_map == {
        "groups_by_key": build_keeper_source_entry_typed_relation_group_map(
            keeper_source_entry_typed_relation_groups["groups"]
        )
    }
    keeper_typed_relation_group_coverages = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_typed_relation_group_coverages"]
    assert keeper_typed_relation_group_coverages == (
        build_keeper_typed_relation_group_coverage_projection(
            buckets=keeper_state_after_action["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_state_after_action["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_state_after_action["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    keeper_typed_relation_group_coverage_map = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_typed_relation_group_coverage_map"]
    assert keeper_typed_relation_group_coverage_map == {
        "coverages_by_key": build_keeper_typed_relation_group_coverage_map(
            keeper_typed_relation_group_coverages["coverages"]
        )
    }
    coverages_by_key = keeper_typed_relation_group_coverage_map["coverages_by_key"]
    assert all(
        coverage["coverage_key"] in coverages_by_key
        and coverages_by_key[coverage["coverage_key"]] == coverage
        for coverage in keeper_typed_relation_group_coverages["coverages"]
    )
    typed_relation_groups_by_source_index_key = keeper_source_entry_typed_relation_group_map[
        "groups_by_key"
    ]
    assert keeper_typed_relation_group_coverage_owner_refs_are_consistent(
        coverages_by_key=coverages_by_key,
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        buckets_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
        typed_coverage_groups_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
    )
    keeper_typed_coverage_group_owner_coverages = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_typed_coverage_group_owner_coverages"]
    assert keeper_typed_coverage_group_owner_coverages == (
        build_keeper_typed_coverage_group_owner_coverage_projection(
            buckets=keeper_state_after_action["canonical_projection"][
                "keeper_consequence_source_buckets"
            ]["buckets"],
            memberships_by_key=keeper_state_after_action["canonical_projection"][
                "keeper_owning_entity_consequence_memberships"
            ]["memberships_by_key"],
            edges=keeper_state_after_action["canonical_projection"][
                "keeper_consequence_source_entity_edges"
            ]["edges"],
        )
    )
    assert {"bucket", "membership", "edge"} == {
        coverage["coverage_kind"]
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    }
    keeper_typed_coverage_group_owner_coverage_map = keeper_state_after_action[
        "canonical_projection"
    ]["keeper_consequence_typed_coverage_group_owner_coverage_map"]
    owner_coverages_by_key = keeper_typed_coverage_group_owner_coverage_map[
        "coverages_by_key"
    ]
    assert owner_coverages_by_key == (
        build_keeper_typed_coverage_group_owner_coverage_map(
            keeper_typed_coverage_group_owner_coverages["coverages"]
        )
    )
    assert all(
        coverage["owner_coverage_key"] in owner_coverages_by_key
        and owner_coverages_by_key[coverage["owner_coverage_key"]] == coverage
        for coverage in keeper_typed_coverage_group_owner_coverages["coverages"]
    )
    assert keeper_typed_coverage_group_owner_coverages_are_consistent(
        owner_coverages=keeper_typed_coverage_group_owner_coverages["coverages"],
        owner_coverage_map=owner_coverages_by_key,
        typed_coverage_groups_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ]["groups_by_key"],
        buckets_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_bucket_map"
        ]["buckets_by_key"],
        memberships_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_membership_map"
        ]["memberships_by_key"],
        edges_by_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entity_edge_map"
        ]["edges_by_key"],
    )
    assert keeper_source_entry_coverage_refs_are_consistent(
        entries=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_index"
        ]["entries"],
        entries_by_source_index_key=keeper_source_index_map["entries_by_key"],
        entries_by_entry_key=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_map"
        ]["entries_by_key"],
        typed_relation_groups_by_key=typed_relation_groups_by_source_index_key,
        coverages_by_key=coverages_by_key,
        typed_coverage_groups=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_groups"
        ]["groups"],
        typed_coverage_group_map=keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_entry_typed_coverage_group_map"
        ],
        owner_coverages_by_key=owner_coverages_by_key,
    )
    assert {"bucket", "membership", "edge"} == {
        coverage["coverage_kind"]
        for coverage in keeper_typed_relation_group_coverages["coverages"]
    }
    assert all(
        group["group_key"] == group["source_index_key"]
        and group["group_key"] in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[group["group_key"]] == group
        for group in keeper_source_entry_typed_relation_groups["groups"]
    )
    assert all(
        relation["typed_relation_group_key"] == relation["source_index_key"]
        and relation["typed_relation_group_key"] in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[
            relation["typed_relation_group_key"]
        ]["group_key"]
        == relation["typed_relation_group_key"]
        and typed_relation_groups_by_source_index_key[
            relation["typed_relation_group_key"]
        ]["source_index_key"]
        == relation["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][relation["relation_key"]]
        == relation
        for relation in keeper_source_entry_relations["relations"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        for coverage in coverages_by_key.values()
        for key in coverage["typed_relation_group_keys"]
    )
    assert all(
        entry["source_index_key"] in keeper_source_index_map["entries_by_key"]
        and entry["typed_relation_group_key"]
        == entry["source_index_key"]
        == entry["entry_key"]
        and entry["typed_relation_group_key"] in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[
            entry["typed_relation_group_key"]
        ]["group_key"]
        == entry["typed_relation_group_key"]
        and typed_relation_groups_by_source_index_key[
            entry["typed_relation_group_key"]
        ]["source_index_key"]
        == entry["source_index_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    assert all(
        typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "bucket_relation_keys"
        ]
        == entry["bucket_relation_keys"]
        and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "membership_relation_keys"
        ]
        == entry["membership_relation_keys"]
        and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "edge_relation_keys"
        ]
        == entry["edge_relation_keys"]
        and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "bucket_relation_count"
        ]
        == len(entry["bucket_relation_keys"])
        and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "membership_relation_count"
        ]
        == len(entry["membership_relation_keys"])
        and typed_relation_groups_by_source_index_key[entry["typed_relation_group_key"]][
            "edge_relation_count"
        ]
        == len(entry["edge_relation_keys"])
        and sorted(
            [
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "bucket_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "membership_relation_keys"
                ],
                *typed_relation_groups_by_source_index_key[
                    entry["typed_relation_group_key"]
                ][
                    "edge_relation_keys"
                ],
            ]
        )
        == entry["relation_keys"]
        for entry in keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_index"
        ]["entries"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["bucket_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["bucket_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "membership"
        and keeper_source_entry_relation_map["relations_by_key"][key]["membership_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["membership_relation_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == group["source_index_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "edge"
        and keeper_source_entry_relation_map["relations_by_key"][key]["edge_key"]
        == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        for group in keeper_source_entry_typed_relation_groups["groups"]
        for key in group["edge_relation_keys"]
    )
    assert all(
        key in keeper_source_bucket_map["buckets_by_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        for key in entry["bucket_keys"]
    )
    assert all(
        key in keeper_membership_map["memberships_by_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        for key in entry["membership_keys"]
    )
    assert all(
        key in keeper_source_entity_edge_map["edges_by_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        for key in entry["edge_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        == entry["source_index_key"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
        for key in entry["relation_keys"]
    )
    assert all(
        build_keeper_relation_related_keys(
            relation_keys=entry["relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="bucket",
        )
        == entry["bucket_keys"]
        and build_keeper_relation_related_keys(
            relation_keys=entry["relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="membership",
        )
        == entry["membership_keys"]
        and build_keeper_relation_related_keys(
            relation_keys=entry["relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="edge",
        )
        == entry["edge_keys"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    assert all(
        sorted(
            [
                *entry["bucket_relation_keys"],
                *entry["membership_relation_keys"],
                *entry["edge_relation_keys"],
            ]
        )
        == entry["relation_keys"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    assert all(
        all(
            key in keeper_source_entry_relation_map["relations_by_key"]
            and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
            == "bucket"
            and keeper_source_entry_relation_map["relations_by_key"][key]["bucket_key"]
            == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
            for key in entry["bucket_relation_keys"]
        )
        and build_keeper_relation_related_keys(
            relation_keys=entry["bucket_relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="bucket",
        )
        == entry["bucket_keys"]
        and all(
            key in keeper_source_entry_relation_map["relations_by_key"]
            and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
            == "membership"
            and keeper_source_entry_relation_map["relations_by_key"][key]["membership_key"]
            == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
            for key in entry["membership_relation_keys"]
        )
        and build_keeper_relation_related_keys(
            relation_keys=entry["membership_relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="membership",
        )
        == entry["membership_keys"]
        and all(
            key in keeper_source_entry_relation_map["relations_by_key"]
            and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
            == "edge"
            and keeper_source_entry_relation_map["relations_by_key"][key]["edge_key"]
            == keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
            for key in entry["edge_relation_keys"]
        )
        and build_keeper_relation_related_keys(
            relation_keys=entry["edge_relation_keys"],
            relations_by_key=keeper_source_entry_relation_map["relations_by_key"],
            relation_kind="edge",
        )
        == entry["edge_keys"]
        for entry in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_index"]["entries"]
    )
    assert all(
        key
        in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_entry_map"][
            "entries_by_key"
        ]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["flat_entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "bucket"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"] == bucket["bucket_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["relation_keys"]
    )
    assert all(
        bucket["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=bucket["source_index_keys"],
        )
        == bucket["source_index_keys"]
        == bucket["flat_entry_keys"]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in bucket["source_index_keys"]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
        for key in bucket["typed_relation_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in bucket["relation_keys"]
        )
        == bucket["source_index_keys"]
        for bucket in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_buckets"]["buckets"]
    )
    assert all(
        key
        in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_entry_map"][
            "entries_by_key"
        ]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for key in membership["entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for key in membership["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"]
        == "membership"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        == membership["membership_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in membership["source_index_keys"]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for key in membership["relation_keys"]
    )
    assert all(
        membership["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=membership["source_index_keys"],
        )
        == membership["source_index_keys"]
        == membership["entry_keys"]
        for membership in keeper_membership_map["memberships_by_key"].values()
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in membership["source_index_keys"]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for key in membership["typed_relation_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in membership["relation_keys"]
        )
        == membership["source_index_keys"]
        for membership in keeper_membership_map["memberships_by_key"].values()
    )
    assert all(
        membership["membership_key"] in keeper_membership_map["memberships_by_key"]
        for membership in keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_memberships"
        ]["memberships_by_key"].values()
    )
    assert all(
        key
        in keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_memberships"
        ]["memberships_by_key"]
        for bucket in keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_buckets"
        ]["buckets"]
        for key in bucket["owning_entity_membership_keys"]
    )
    bucket_keys = {
        bucket["bucket_key"]
        for bucket in keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_buckets"
        ]["buckets"]
    }
    assert all(
        key in bucket_keys
        for membership in keeper_state_after_action["canonical_projection"][
            "keeper_owning_entity_consequence_memberships"
        ]["memberships_by_key"].values()
        for key in membership["source_bucket_keys"]
    )
    assert all(
        bucket["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for bucket in keeper_state_after_action["canonical_projection"][
            "keeper_consequence_source_buckets"
        ]["buckets"]
    )
    assert all(
        bucket_key in keeper_source_bucket_map["buckets_by_key"]
        for membership in keeper_membership_map["memberships_by_key"].values()
        for bucket_key in membership["source_bucket_keys"]
    )
    assert all(
        edge["entry_keys"]
        and all(entry_key in keeper_source_index_map["entries_by_key"] for entry_key in edge["entry_keys"])
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        edge["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        and edge["membership_key"]
        in keeper_membership_map["memberships_by_key"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        entry_key
        in keeper_state_after_action["canonical_projection"]["keeper_consequence_source_entry_map"][
            "entries_by_key"
        ]
        for edge in keeper_source_entity_edges["edges"]
        for entry_key in edge["entry_keys"]
    )
    assert all(
        key in keeper_source_index_map["entries_by_key"]
        for edge in keeper_source_entity_edges["edges"]
        for key in edge["source_index_keys"]
    )
    assert all(
        key in keeper_source_entry_relation_map["relations_by_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["relation_kind"] == "edge"
        and keeper_source_entry_relation_map["relations_by_key"][key]["related_key"]
        == edge["edge_key"]
        and keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
        in edge["source_index_keys"]
        for edge in keeper_source_entity_edges["edges"]
        for key in edge["relation_keys"]
    )
    assert all(
        edge["typed_relation_group_keys"]
        == build_keeper_typed_relation_group_keys(
            source_index_keys=edge["source_index_keys"],
        )
        == edge["source_index_keys"]
        == edge["entry_keys"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        key in typed_relation_groups_by_source_index_key
        and typed_relation_groups_by_source_index_key[key]["group_key"] == key
        and typed_relation_groups_by_source_index_key[key]["source_index_key"]
        in edge["source_index_keys"]
        for edge in keeper_source_entity_edges["edges"]
        for key in edge["typed_relation_group_keys"]
    )
    assert all(
        sorted(
            keeper_source_entry_relation_map["relations_by_key"][key]["source_index_key"]
            for key in edge["relation_keys"]
        )
        == edge["source_index_keys"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        edge["edge_key"] in keeper_source_entity_edge_map["edges_by_key"]
        for edge in keeper_source_entity_edges["edges"]
    )
    assert all(
        relation["relation_key"] in keeper_source_entry_relation_map["relations_by_key"]
        and relation["source_index_key"] in keeper_source_index_map["entries_by_key"]
        and (
            relation["relation_kind"] == "bucket"
            and relation["related_key"] in keeper_source_bucket_map["buckets_by_key"]
            or relation["relation_kind"] == "membership"
            and relation["related_key"] in keeper_membership_map["memberships_by_key"]
            or relation["relation_kind"] == "edge"
            and relation["related_key"] in keeper_source_entity_edge_map["edges_by_key"]
        )
        for relation in keeper_source_entry_relations["relations"]
    )
    assert all(
        relation["relation_key"] in keeper_source_entry_relation_map["relations_by_key"]
        for relation in keeper_source_entry_relation_map["relations_by_key"].values()
    )
    assert all(
        relation["source_index_key"] in keeper_source_index_map["entries_by_key"]
        and (
            relation["relation_kind"] == "bucket"
            and relation["related_key"] in keeper_source_bucket_map["buckets_by_key"]
            or relation["relation_kind"] == "membership"
            and relation["related_key"] in keeper_membership_map["memberships_by_key"]
            or relation["relation_kind"] == "edge"
            and relation["related_key"] in keeper_source_entity_edge_map["edges_by_key"]
        )
        for relation in keeper_source_entry_relations["relations"]
    )
    assert all(
        relation["bucket_key"] == relation["related_key"]
        and relation["membership_key"] is None
        and relation["edge_key"] is None
        and relation["bucket_key"] in keeper_source_bucket_map["buckets_by_key"]
        for relation in keeper_source_entry_relations["relations"]
        if relation["relation_kind"] == "bucket"
    )
    assert all(
        relation["membership_key"] == relation["related_key"]
        and relation["bucket_key"] is None
        and relation["edge_key"] is None
        and relation["membership_key"] in keeper_membership_map["memberships_by_key"]
        for relation in keeper_source_entry_relations["relations"]
        if relation["relation_kind"] == "membership"
    )
    assert all(
        relation["edge_key"] == relation["related_key"]
        and relation["bucket_key"] is None
        and relation["membership_key"] is None
        and relation["edge_key"] in keeper_source_entity_edge_map["edges_by_key"]
        for relation in keeper_source_entry_relations["relations"]
        if relation["relation_kind"] == "edge"
    )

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
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_index"] == {
        "entries": []
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_index_map"] == {
        "entries_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_buckets"] == {
        "buckets": []
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_bucket_map"] == {
        "buckets_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_entry_map"] == {
        "entries_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_owning_entity_consequence_memberships"
    ] == {
        "memberships_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_owning_entity_consequence_membership_map"
    ] == {
        "memberships_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_entity_edges"] == {
        "edges": []
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_entity_edge_map"] == {
        "edges_by_key": {}
    }
    assert keeper_state_after_rollback["canonical_projection"]["keeper_consequence_source_entry_relations"] == {
        "relations": []
    }
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_source_entry_relation_map"
    ] == {"relations_by_key": {}}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_groups"
    ] == {"groups": []}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_source_entry_typed_relation_group_map"
    ] == {"groups_by_key": {}}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_typed_relation_group_coverages"
    ] == {"coverages": []}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_typed_relation_group_coverage_map"
    ] == {"coverages_by_key": {}}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_typed_coverage_group_owner_coverages"
    ] == {"coverages": []}
    assert keeper_state_after_rollback["canonical_projection"][
        "keeper_consequence_typed_coverage_group_owner_coverage_map"
    ] == {"coverages_by_key": {}}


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
        "message": "未找到会话 missing-rollback",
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
        "message": "未找到版本 99 的会话快照",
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
        raise ConflictError("会话状态版本冲突，请重新加载后再试")

    monkeypatch.setattr(repository, "rollback", _conflicting_rollback, raising=False)

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )

    assert rollback_response.status_code == 409
    assert rollback_response.json()["detail"] == {
        "code": "rollback_state_conflict",
        "message": "会话状态版本冲突，请重新加载后再试",
        "session_id": session_id,
        "target_version": 1,
        "scope": "rollback_state",
    }
    snapshot_after_rollback = _get_snapshot(client, session_id)
    assert snapshot_after_rollback == snapshot_before_rollback
