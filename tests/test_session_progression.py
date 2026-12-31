from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import (make_participant, make_scenario)


def test_human_player_action_is_recorded_authoritatively(client: TestClient) -> None:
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
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我检查门锁。",
            "structured_action": {"type": "investigate", "target": "door_lock"},
        },
    )
    payload = action_response.json()

    assert action_response.status_code == 202
    assert payload["draft_action"] is None
    assert payload["authoritative_event"]["text"] == "我检查门锁。"
    assert payload["language_preference"] == "zh-CN"
    assert payload["state_version"] == 2

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert keeper_state["canonical_projection"]["active_scene_id"] == keeper_state["current_scene"]["scene_id"]
    assert keeper_state["canonical_projection"]["world_time_state"]["current_phase"] == keeper_state["current_scene"]["phase"]


def test_keeper_view_exposes_initial_canonical_beat_and_scene_gate_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "调查员刚抵达旅店前厅。",
                        "phase": "setup",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe",
                                "text": "确认前厅是否有新的出入痕迹",
                                "beat_id": "beat.lobby_watch",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.reading_room",
                        "title": "阅览室",
                        "summary": "一扇侧门通往一间安静的阅览室。",
                        "phase": "investigation",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.reading_room.search",
                                "text": "在阅览室搜集账本碎页",
                                "beat_id": "beat.reading_room_search",
                            }
                        ],
                    },
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅气氛",
                        "start_unlocked": True,
                    },
                    {
                        "beat_id": "beat.reading_room_search",
                        "title": "转入阅览室调查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.reading_room"],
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert keeper_state["canonical_projection"]["active_beat_id"] == "beat.lobby_watch"
    beat_status_by_id = {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }
    assert beat_status_by_id["beat.lobby_watch"] == "current"
    assert beat_status_by_id["beat.reading_room_search"] == "locked"
    objective_status_by_id = {
        objective["objective_id"]: objective
        for objective in keeper_state["canonical_projection"]["objectives"]
    }
    assert objective_status_by_id["objective.lobby.observe"]["status"] == "active"
    assert objective_status_by_id["objective.lobby.observe"]["activation_source"] == "imported_scaffold"
    assert objective_status_by_id["objective.reading_room.search"]["status"] == "available"
    assert (
        objective_status_by_id["objective.reading_room.search"]["activation_source"]
        == "imported_scaffold"
    )
    reading_room_gate = next(
        gate
        for gate in keeper_state["canonical_projection"]["scene_gates"]
        if gate["target_scene_id"] == "scene.reading_room"
    )
    assert reading_room_gate["status"] == "available"
    assert reading_room_gate["source_kind"] == "scenario_start"


def test_keeper_view_registers_current_beat_fallback_objective_in_canonical_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "调查员暂时被困在前厅里整理线索。",
                        "phase": "setup",
                        "revealed": True,
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅异常",
                        "scene_objective": "确认大门附近是否有新的泥点",
                        "start_unlocked": True,
                    }
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    fallback_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "beat:beat.lobby_watch"
    )
    assert fallback_objective["status"] == "active"
    assert fallback_objective["activation_source"] == "beat_fallback"


def test_keeper_grouped_source_buckets_group_same_ref_across_layers_in_imported_snapshot(
    client: TestClient,
) -> None:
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
                        "summary": "调查员在前厅整理一组互相矛盾的线索。",
                        "phase": "setup",
                        "revealed": True,
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared",
                                "text": "确认重复出现的后续线索究竟归属哪条推进链",
                                "beat_id": "beat.lobby_watch",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret",
                        "title": "封闭账房",
                        "summary": "账房里还留着一条被多层后果同时指向的追查线。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_watch",
                        "title": "观察前厅异常",
                        "start_unlocked": True,
                        "complete_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.lobby"],
                            }
                        },
                        "next_beats": ["beat.shared_target"],
                    },
                    {
                        "beat_id": "beat.shared_target",
                        "title": "追查被多层同时指向的后续线索",
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    snapshot = client.get(f"/sessions/{session_id}/snapshot").json()
    canonical_state = snapshot["canonical_state"]
    progress_state = snapshot["progress_state"]
    progress_state["active_scene_objectives"] = [
        objective
        for objective in progress_state["active_scene_objectives"]
        if objective["objective_id"] != "objective.lobby.shared"
    ]
    progress_state["completed_objectives"] = ["objective.lobby.shared"]
    progress_state["completed_scene_objectives"] = ["objective.lobby.shared"]
    progress_state["completed_objective_history"] = [
        {
            "objective_id": "objective.lobby.shared",
            "text": "确认重复出现的后续线索究竟归属哪条推进链",
            "scene_id": "scene.lobby",
            "beat_id": "beat.lobby_watch",
            "origin": "scene",
            "source_action_id": "action.objective",
            "trigger_reason": "synthetic_import_alignment",
            "completed_at": snapshot["updated_at"],
        }
    ]
    objective_runtime = canonical_state["objective_runtime"]["objective.lobby.shared"]
    objective_runtime.update(
        {
            "status": "completed",
            "completion_source": "beat_consequence",
            "consequence_source": "beat_consequence",
            "attribution_mode": "objective_scoped",
            "triggered_beat_refs": ["beat.shared_target"],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "objective_triggered_beat",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "applied_by_action_id": "action.objective",
            "applied_at_version": 2,
        }
    )
    canonical_state["beat_owned_fallback_runtime"] = {
        "beat.lobby_watch": {
            "source_beat_id": "beat.lobby_watch",
            "follow_up_beat_refs": ["beat.shared_target"],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "beat_owned_follow_up",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "ownership_mode": "default_next_beat_progression",
            "applied_by_action_id": "action.beat",
            "applied_at_version": 3,
        }
    }
    canonical_state["scene_gate_owned_residual_runtime"] = {
        "scene.secret": {
            "target_scene_id": "scene.secret",
            "gate_id": "gate:scene.lobby->scene.secret",
            "residual_beat_refs": ["beat.shared_target"],
            "residual_gate_refs": [],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "scene_gate_residual_beat",
                    "target_kind": "beat",
                    "ownership_status": "owned",
                    "visibility_hint": "target_unknown",
                }
            ],
            "ownership_mode": "scene_gate_owned",
            "residual_source": "scene_reveal",
            "applied_by_action_id": "action.scene_gate",
            "applied_at_version": 4,
        }
    }
    canonical_state["unresolved_residual_runtime"] = {
        "unresolved.shared": {
            "unresolved_id": "unresolved.shared",
            "source_beat_ids": ["beat.lobby_watch"],
            "residual_scene_refs": [],
            "residual_beat_refs": ["beat.shared_target"],
            "residual_gate_refs": [],
            "normalized_source_refs": [
                {
                    "source_ref_id": "beat.shared_target",
                    "source_ref_kind": "beat_ref",
                    "source_ref_origin": "action_triggered_beat",
                    "target_kind": "beat",
                    "ownership_status": "unresolved",
                    "visibility_hint": "target_unknown",
                }
            ],
            "unresolved_scope": "action_level",
            "unresolved_mode": "action_level_mixed_gate_beat_overlap",
            "unresolved_source_kind": "action_level_batch",
            "applied_by_action_id": "action.unresolved",
            "applied_at_version": 5,
        }
    }

    import_response = client.post("/sessions/import", json=snapshot)
    assert import_response.status_code == 201
    imported_session_id = import_response.json()["new_session_id"]

    keeper_state = client.get(
        f"/sessions/{imported_session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()


def test_keeper_scene_reveal_registers_objective_activation_source_in_canonical_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "调查员在前厅等待老板松口。",
                        "phase": "setup",
                        "revealed": True,
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房里有一本被撕过页的旧账册。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_room.ledgers",
                                "text": "确认账房暗格里是否藏着旧账本",
                            }
                        ],
                    },
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    keeper_id = client.get(f"/sessions/{session_id}/snapshot").json()["keeper_id"]
    assert client.post(f"/app/sessions/{session_id}/keeper/lifecycle", data={
        "operator_id": keeper_id, "expected_state_version": 1, "target_status": "active",
    }).status_code == 200
    moved = client.post(f"/sessions/{session_id}/keeper/scene-transition", json={
        "operator_id": keeper_id, "expected_state_version": 2, "target_scene_id": "scene.secret_room", "reason": "老板松口，带人进了账房。",
        "public_title": "账房", "public_summary": "桌上摊着一本旧账册。",
        "transition_confirmed": True, "keeper_override_confirmed": True,
    })
    assert moved.status_code == 201, moved.text

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    secret_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.secret_room.ledgers"
    )
    assert secret_objective["status"] == "active"
    assert secret_objective["activation_source"] == "scene_reveal"
    assert investigator_state["canonical_projection"]["objectives"] == []


def test_ai_player_action_creates_reviewable_draft(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ai-1",
            "action_text": "我建议先检查壁炉。",
            "structured_action": {"type": "suggest_action", "target": "fireplace"},
        },
    )
    payload = action_response.json()

    assert action_response.status_code == 202
    assert payload["authoritative_event"] is None
    assert payload["draft_action"]["review_status"] == "pending"
    assert payload["draft_action"]["behavior_context"] == []
    assert payload["state_version"] == 2

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    assert all(
        event["event_type"] != "reviewed_action" for event in keeper_state["visible_events"]
    )
    assert all(
        event["text"] != "我建议先检查壁炉。" for event in keeper_state["visible_events"]
    )
    assert len(keeper_state["visible_draft_actions"]) == 1

    repeated_keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
