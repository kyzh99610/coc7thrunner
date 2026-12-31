from __future__ import annotations

from fastapi.testclient import TestClient

from tests.helpers import (make_participant, make_scenario)


def test_investigator_view_does_not_leak_other_private_state(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "调查员站在旅店前厅，门外雨声不断。",
                        "phase": "setup",
                        "revealed": True,
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房里藏着不该公开的旧档案。",
                        "phase": "investigation",
                        "revealed": True,
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_ledgers",
                                "text": "确认账房暗格里的旧账本",
                            }
                        ],
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.secret_key",
                        "title": "暗袋钥匙",
                        "text": "一枚只记录在 keeper 侧的备用钥匙。",
                        "visibility_scope": "kp_only",
                    }
                ],
                npcs=[
                    {
                        "npc_id": "npc.hidden_witness",
                        "name": "账房目击者",
                        "role": "隐藏证人",
                        "initial_attitude": "silent",
                    }
                ],
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    session_id = start_response.json()["session_id"]

    private_action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我偷偷把信纸藏进外套口袋。",
            "structured_action": {"type": "hide_item", "target": "letter"},
            "visibility_scope": "investigator_private",
        },
    )
    assert private_action_response.status_code == 202

    actor_one_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    )
    actor_two_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    )
    keeper_view = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    )

    actor_one_payload = actor_one_view.json()
    actor_two_payload = actor_two_view.json()
    keeper_payload = keeper_view.json()

    assert any(
        event["text"] == "我偷偷把信纸藏进外套口袋。"
        for event in actor_one_payload["visible_events"]
    )
    assert all(
        event["text"] != "我偷偷把信纸藏进外套口袋。"
        for event in actor_two_payload["visible_events"]
    )
    assert actor_one_payload["own_private_state"]["private_notes"] == ["林舟 的私人笔记"]
    assert actor_two_payload["own_private_state"]["private_notes"] == ["周岚 的私人笔记"]
    assert actor_two_payload["visible_private_state_by_actor"] == {}
    assert actor_two_payload["behavior_memory_by_actor"] == {}
    assert actor_one_payload["canonical_projection"]["clues"] == []
    assert actor_two_payload["canonical_projection"]["clues"] == []
    assert actor_one_payload["canonical_projection"]["scene_gates"] == []
    assert actor_two_payload["canonical_projection"]["scene_gates"] == []
    assert actor_one_payload["canonical_projection"]["objectives"] == []
    assert actor_two_payload["canonical_projection"]["objectives"] == []
    assert actor_one_payload["canonical_projection"]["npcs"] == []
    assert actor_two_payload["canonical_projection"]["npcs"] == []
    assert keeper_payload["canonical_projection"]["clues"][0]["clue_id"] == "clue.secret_key"
    assert keeper_payload["canonical_projection"]["scene_gates"][0]["target_scene_id"] == "scene.secret_room"
    hidden_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.secret_ledgers"
    )
    assert hidden_objective["status"] == "hidden"
    assert hidden_objective["activation_source"] == "imported_scaffold"
    assert keeper_payload["canonical_projection"]["npcs"][0]["npc_id"] == "npc.hidden_witness"
    assert set(keeper_payload["visible_private_state_by_actor"].keys()) == {
        "investigator-1",
        "investigator-2",
    }


def test_investigator_projection_does_not_leak_hidden_objective_consequence_refs(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "前厅里散着潮湿脚印。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.hidden_ledger_hint"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.public_trace",
                                "text": "确认脚印是否通向隐藏账房",
                                "beat_id": "beat.public_trace",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房深处藏着一本不该被公开的旧账本。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                        "scene_objectives": [
                            {
                                "objective_id": "objective.secret_ledgers",
                                "text": "确认账房暗格里的旧账本",
                                "beat_id": "beat.secret_ledgers",
                            }
                        ],
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "title": "带泥灰的账房钥匙",
                        "text": "钥匙表面沾着通往账房的灰痕。",
                        "visibility_scope": "shared_clue",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.public_trace",
                        "title": "确认脚印方向",
                        "start_unlocked": True,
                        "next_beats": ["beat.secret_ledgers"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.hidden_ledger_hint"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.secret_room"}],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.public_trace",
                                        "scene_id": "scene.public_lobby",
                                    }
                                ],
                            }
                        ],
                    },
                    {
                        "beat_id": "beat.secret_ledgers",
                        "title": "深入账房调查",
                        "unlock_when": {
                            "current_scene_in": {
                                "scene_ids": ["scene.secret_room"],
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
            "action_text": "我捡起钥匙，确认脚印直通封闭账房。",
            "structured_action": {"type": "inspect_trace"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.hidden_ledger_hint",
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

    investigator_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert investigator_payload["canonical_projection"]["objectives"] == []
    assert investigator_payload["canonical_projection"]["scene_gates"] == []
    assert investigator_payload["canonical_projection"]["available_scene_gate_refs"] == []
    assert investigator_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    assert investigator_payload["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert investigator_payload["canonical_projection"]["unresolved_residuals"] == []
    assert all(
        beat["beat_id"] != "beat.secret_ledgers"
        for beat in investigator_payload["canonical_projection"]["beats"]
    )

    completed_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.public_trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["consequence_source"] == "beat_consequence"
    assert completed_objective["attribution_mode"] == "objective_scoped"
    assert "scene.secret_room" in completed_objective["triggered_gate_refs"]
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None
    assert completed_objective["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
        }
    ]

    assert keeper_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    scene_gate_owned_residual = next(
        residual
        for residual in keeper_payload["canonical_projection"]["scene_gate_owned_residuals"]
        if residual["target_scene_id"] == "scene.secret_room"
    )
    assert scene_gate_owned_residual["residual_beat_refs"] == ["beat.secret_ledgers"]
    assert scene_gate_owned_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_hidden",
        }
    ]
    assert scene_gate_owned_residual["ownership_mode"] == "scene_gate_owned"
    assert scene_gate_owned_residual["residual_source"] == "scene_reveal"


def test_investigator_projection_does_not_leak_hidden_action_level_unresolved_scene_source_batch(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "language_preference": "zh-CN",
            "scenario": make_scenario(
                start_scene_id="scene.public_lobby",
                scenes=[
                    {
                        "scene_id": "scene.public_lobby",
                        "title": "旅店前厅",
                        "summary": "柜台旁压着一张写有账房编号的备忘。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.hidden_ledger_hint"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.public_trace",
                                "text": "确认备忘是否真的指向隐藏账房",
                                "beat_id": "beat.public_trace",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.secret_room",
                        "title": "封闭账房",
                        "summary": "账房深处藏着一本不该公开的旧账本。",
                        "phase": "investigation",
                        "visibility_scope": "kp_only",
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "title": "带泥灰的账房备忘",
                        "text": "备忘里写着账房还有一册必须立即核对的账页。",
                        "visibility_scope": "shared_clue",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.public_trace",
                        "title": "确认备忘指向",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.hidden_ledger_hint"}
                        },
                        "consequences": [
                            {
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.public_trace",
                                        "scene_id": "scene.public_lobby",
                                    }
                                ],
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.secret_room"}],
                                "unlock_beat_ids": ["beat.secret_ledgers"],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.secret_ledgers",
                        "title": "深入账房核对旧账页",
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
            "action_text": "我翻看备忘，确认它确实指向封闭账房里的旧账页。",
            "structured_action": {"type": "inspect_hidden_note"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.hidden_ledger_hint",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_hidden_note",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202

    investigator_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_payload = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()

    assert investigator_payload["canonical_projection"]["objectives"] == []
    assert investigator_payload["canonical_projection"]["scene_gates"] == []
    assert investigator_payload["canonical_projection"]["available_scene_gate_refs"] == []
    assert investigator_payload["canonical_projection"]["beat_owned_fallbacks"] == []
    assert investigator_payload["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert investigator_payload["canonical_projection"]["unresolved_residuals"] == []
    assert all(
        beat["beat_id"] != "beat.secret_ledgers"
        for beat in investigator_payload["canonical_projection"]["beats"]
    )

    completed_objective = next(
        objective
        for objective in keeper_payload["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.public_trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_gate_refs"] == []
    assert completed_objective["triggered_beat_refs"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_payload["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.public_trace"]
    assert unresolved_residual["residual_scene_refs"] == ["scene.secret_room"]
    assert unresolved_residual["residual_gate_refs"] == ["scene.secret_room"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.secret_ledgers"]
    assert unresolved_residual["unresolved_scope"] == "action_level"
    assert unresolved_residual["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "scene_ref",
            "source_ref_origin": "action_triggered_scene",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
        },
        {
            "source_ref_id": "scene.secret_room",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "action_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "unresolved",
            "visibility_hint": "target_hidden",
        },
        {
            "source_ref_id": "beat.secret_ledgers",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "action_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "unresolved",
            "visibility_hint": "target_unknown",
        },
    ]
