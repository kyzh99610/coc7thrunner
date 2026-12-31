from __future__ import annotations

from fastapi.testclient import TestClient

from coc_runner.domain.errors import ConflictError
from tests.helpers import (make_participant, make_scenario)


def _register_spot_hidden_rule(client: TestClient, *, source_id: str = "authoritative-rule") -> None:
    register_response = client.post(
        "/knowledge/register-source",
        json={
            "source_id": source_id,
            "source_kind": "rulebook",
            "source_format": "markdown",
            "source_title_zh": "侦查规则",
            "document_identity": source_id,
            "default_priority": 40,
            "is_authoritative": True,
        },
    )
    assert register_response.status_code == 201
    ingest_response = client.post(
        "/knowledge/ingest-text",
        json={
            "source_id": source_id,
            "content": "# 侦查\n侦查用于发现隐藏线索与可疑痕迹。",
        },
    )
    assert ingest_response.status_code == 200


def _get_snapshot(client: TestClient, session_id: str) -> dict:
    snapshot_response = client.get(f"/sessions/{session_id}/snapshot")
    assert snapshot_response.status_code == 200
    return snapshot_response.json()


def test_human_authoritative_action_executes_structured_effects(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="human-authoritative-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "地板灰痕",
                        "text": "地板上的灰痕指向旅店走廊深处。",
                        "visibility_scope": "kp_only",
                    }
                ]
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
            "action_text": "我检查地板灰痕并收起一枚破损徽章。",
            "structured_action": {
                "type": "investigate_floor",
                "required_handoff_topic": "term:spot_hidden",
            },
            "effects": {
                "scene_transitions": [
                    {
                        "title": "旅店走廊",
                        "summary": "调查员沿着灰痕推进到旅店走廊。",
                        "phase": "investigation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉提升"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "地板灰痕",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "discovered_via": "investigate_floor",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "san_delta": -1}],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["破损徽章"]}
                ],
                "status_effects": [
                    {"actor_id": "investigator-1", "add_status_effects": ["紧张"]}
                ],
            },
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()

    assert action_payload["authoritative_action"]["source_type"] == "human_player"
    assert action_payload["authoritative_action"]["effects"]["scene_transitions"]
    assert action_payload["authoritative_action"]["applied_effects"]
    assert action_payload["authoritative_event"]["structured_payload"]["effects"]["inventory_effects"]

    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    assert investigator_state["current_scene"]["title"] == "旅店走廊"
    assert investigator_state["own_character_state"]["current_sanity"] == 59
    assert investigator_state["own_character_state"]["inventory"] == ["破损徽章"]
    assert investigator_state["own_character_state"]["status_effects"] == ["紧张"]
    clue = investigator_state["scenario"]["clues"][0]
    assert clue["title"] == "地板灰痕"
    assert clue["status"] == "private_to_actor"
    assert clue["discovered_via"] == "investigate_floor"
    assert keeper_state["visible_authoritative_actions"][0]["source_type"] == "human_player"
    assert keeper_state["visible_authoritative_actions"][0]["applied_effects"]
    assert keeper_state["canonical_projection"]["active_scene_title"] == "旅店走廊"
    assert keeper_state["canonical_projection"]["clues"][0]["revealed"] is True
    assert snapshot_state["canonical_state"]["active_scene_id"] == investigator_state["current_scene"]["scene_id"]
    assert snapshot_state["canonical_state"]["scene_runtime"][investigator_state["current_scene"]["scene_id"]]["status"] == "active"
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["discovered"] is True
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["owner_actor_ids"] == ["investigator-1"]
    assert snapshot_state["canonical_state"]["clue_runtime"][clue["clue_id"]]["reveal_source"] == "direct"


def test_authoritative_action_updates_canonical_beat_scene_gate_and_npc_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "煤气灯照着空荡的大堂。",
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
                        "scene_objectives": [
                            {
                                "objective_id": "objective.office.find_records",
                                "text": "找到能指向地下储物间的记录",
                                "beat_id": "beat.office_records",
                            }
                        ],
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
                        "beat_id": "beat.lobby_pressure",
                        "title": "在前厅确认账房线索",
                        "start_unlocked": True,
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.floorplan"}
                        },
                        "consequences": [
                            {
                                "reveal_scenes": [{"scene_id": "scene.office"}],
                                "unlock_beat_ids": ["beat.office_records"],
                                "npc_attitude_updates": [
                                    {
                                        "npc_id": "npc.innkeeper",
                                        "attitude": "defensive",
                                        "note": "老板开始回避账房与储物间的话题。",
                                    }
                                ],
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
                ],
            ),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    initial_npc = _get_snapshot(client, session_id)["canonical_state"]["npc_runtime"]["npc.innkeeper"]
    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我从柜台后翻出旧图纸，确认账房后方有异常通道。",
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
    authoritative_action_id = action_payload["authoritative_action"]["action_id"]
    applied_version = action_payload["state_version"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    assert keeper_state["canonical_projection"]["active_beat_id"] == "beat.office_records"
    assert keeper_state["canonical_projection"]["completed_beat_ids"] == ["beat.lobby_pressure"]
    assert {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }["beat.lobby_pressure"] == "completed"
    assert {
        beat["beat_id"]: beat["status"] for beat in keeper_state["canonical_projection"]["beats"]
    }["beat.office_records"] == "current"

    office_gate = next(
        gate
        for gate in keeper_state["canonical_projection"]["scene_gates"]
        if gate["target_scene_id"] == "scene.office"
    )
    assert office_gate["status"] == "available"
    assert office_gate["source_kind"] == "beat_completion"
    lobby_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.observe_keeper"
    )
    assert lobby_objective["status"] == "completed"
    assert lobby_objective["activation_source"] == "imported_scaffold"
    assert lobby_objective["completion_source"] == "beat_consequence"
    assert lobby_objective["consequence_source"] == "beat_consequence"
    assert lobby_objective["attribution_mode"] == "objective_scoped"
    assert "scene.office" in lobby_objective["triggered_gate_refs"]
    assert "beat.office_records" in lobby_objective["triggered_beat_refs"]
    assert lobby_objective["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "objective_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
    ]
    assert lobby_objective["applied_by_action_id"] == authoritative_action_id
    assert lobby_objective["applied_at_version"] == applied_version
    office_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.office.find_records"
    )
    assert office_objective["status"] == "active"
    assert office_objective["activation_source"] == "scene_reveal"

    innkeeper_runtime = next(
        npc
        for npc in keeper_state["canonical_projection"]["npcs"]
        if npc["npc_id"] == "npc.innkeeper"
    )
    assert innkeeper_runtime["stance"] == "defensive"
    assert innkeeper_runtime["known_to_investigators"] == initial_npc["known_to_investigators"]
    assert innkeeper_runtime["present_in_scene"] == initial_npc["present_in_scene"]

    assert snapshot_state["canonical_state"]["active_beat_id"] == "beat.office_records"
    assert snapshot_state["canonical_state"]["completed_beat_ids"] == ["beat.lobby_pressure"]
    assert snapshot_state["canonical_state"]["beat_runtime"]["beat.lobby_pressure"]["status"] == "completed"
    assert snapshot_state["canonical_state"]["beat_runtime"]["beat.office_records"]["status"] == "current"
    assert snapshot_state["canonical_state"]["scene_gate_runtime"]["scene.office"]["status"] == "available"
    assert snapshot_state["canonical_state"]["scene_gate_runtime"]["scene.office"]["source_kind"] == "beat_completion"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["status"] == "completed"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["activation_source"] == "imported_scaffold"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["completion_source"] == "beat_consequence"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["consequence_source"] == "beat_consequence"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert "scene.office" in snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["triggered_gate_refs"]
    assert "beat.office_records" in snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["triggered_beat_refs"]
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["normalized_source_refs"] == [
        {
            "source_ref_id": "scene.office",
            "source_ref_kind": "gate_ref",
            "source_ref_origin": "objective_triggered_gate",
            "target_kind": "scene",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
        {
            "source_ref_id": "beat.office_records",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "objective_triggered_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        },
    ]
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["applied_by_action_id"] == authoritative_action_id
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.observe_keeper"]["applied_at_version"] == applied_version
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.office.find_records"]["status"] == "active"
    assert snapshot_state["canonical_state"]["objective_runtime"]["objective.office.find_records"]["activation_source"] == "scene_reveal"
    assert snapshot_state["canonical_state"]["npc_runtime"]["npc.innkeeper"]["stance"] == "defensive"
    current_npc = snapshot_state["canonical_state"]["npc_runtime"]["npc.innkeeper"]
    for field in ("known_to_investigators", "present_in_scene", "active_scene_id", "visibility_scope", "visible_to"):
        assert current_npc[field] == initial_npc[field]


def test_authoritative_action_tightens_next_beat_attribution_for_single_completed_objective(
    client: TestClient,
) -> None:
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.setup.trace"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    beat_owned_fallback = next(
        fallback
        for fallback in keeper_state["canonical_projection"]["beat_owned_fallbacks"]
        if fallback["source_beat_id"] == "beat.setup_trace"
    )
    assert beat_owned_fallback["follow_up_beat_refs"] == ["beat.hallway_followup"]
    assert beat_owned_fallback["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert beat_owned_fallback["ownership_mode"] == "default_next_beat_progression"
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []
    assert keeper_state["canonical_projection"]["unresolved_residuals"] == []

    objective_runtime = snapshot_state["canonical_state"]["objective_runtime"]["objective.setup.trace"]
    assert objective_runtime["attribution_mode"] == "action_fallback"
    assert objective_runtime["triggered_beat_refs"] == []
    assert objective_runtime["linked_next_beat_refs"] == []
    assert objective_runtime["next_beat_attribution_mode"] is None
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["follow_up_beat_refs"] == ["beat.hallway_followup"]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.hallway_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.setup_trace"]["ownership_mode"] == "default_next_beat_progression"
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}
    assert snapshot_state["canonical_state"]["unresolved_residual_runtime"] == {}
    assert snapshot_state["canonical_state"]["active_beat_id"] == "beat.hallway_followup"


def test_authoritative_action_moves_action_level_mixed_scene_source_batch_into_unresolved_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "前厅柜台旁压着一张沾灰的账房备忘。",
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
                        "summary": "账房深处堆着未整理的账页和钥匙。",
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
                                ]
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
            "action_text": "我翻看柜台旁的备忘，确认账房里还有一册需要立刻核对的账页。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.note"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["attribution_mode"] == "action_fallback"
    assert completed_objective["triggered_gate_refs"] == []
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "action_level_mixed_scene_source_batch"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.lobby_note"]
    assert unresolved_residual["residual_scene_refs"] == ["scene.office"]
    assert unresolved_residual["residual_gate_refs"] == ["scene.office"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.office_records"]
    assert unresolved_residual["unresolved_scope"] == "action_level"
    assert unresolved_residual["unresolved_source_kind"] == "mixed_scene_gate_beat_batch"
    assert unresolved_residual["normalized_source_refs"] == [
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

    objective_runtime = snapshot_state["canonical_state"]["objective_runtime"]["objective.lobby.note"]
    assert objective_runtime["attribution_mode"] == "action_fallback"
    assert objective_runtime["triggered_gate_refs"] == []
    assert objective_runtime["triggered_beat_refs"] == []
    unresolved_runtime = next(
        runtime
        for runtime in snapshot_state["canonical_state"]["unresolved_residual_runtime"].values()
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
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_authoritative_action_moves_scene_bound_follow_up_into_scene_gate_owned_runtime(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着被人拖动过的钥匙串和泥痕。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.floorplan"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在掩饰账房入口",
                                "beat_id": "beat.lobby_pressure",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里压着一叠旧维修单和发黄账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.floorplan",
                        "title": "账房旧图纸",
                        "text": "图纸显示账房后方还留着一条封闭通路。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_pressure",
                        "title": "确认前厅账房线索",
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
            "action_text": "我翻出旧图纸，确认账房通道确实存在。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.observe_keeper"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["triggered_gate_refs"] == ["scene.office"]
    assert completed_objective["triggered_beat_refs"] == ["beat.office_records"]
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []

    scene_gate_owned_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["scene_gate_owned_residuals"]
        if residual["target_scene_id"] == "scene.office"
    )
    assert scene_gate_owned_residual["residual_beat_refs"] == ["beat.office_handoff"]
    assert scene_gate_owned_residual["residual_gate_refs"] == []
    assert scene_gate_owned_residual["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.office_handoff",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "scene_gate_residual_beat",
            "target_kind": "beat",
            "ownership_status": "owned",
            "visibility_hint": "target_visible",
        }
    ]
    assert scene_gate_owned_residual["ownership_mode"] == "scene_gate_owned"
    assert scene_gate_owned_residual["residual_source"] == "scene_reveal"

    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "residual_beat_refs"
        ]
        == ["beat.office_handoff"]
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "normalized_source_refs"
        ]
        == [
            {
                "source_ref_id": "beat.office_handoff",
                "source_ref_kind": "beat_ref",
                "source_ref_origin": "scene_gate_residual_beat",
                "target_kind": "beat",
                "ownership_status": "owned",
                "visibility_hint": "target_visible",
            }
        ]
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "ownership_mode"
        ]
        == "scene_gate_owned"
    )
    assert (
        snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"]["scene.office"][
            "residual_source"
        ]
        == "scene_reveal"
    )


def test_authoritative_action_records_unresolved_residual_for_ambiguous_scene_bound_follow_up(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着账房与地下入口的模糊线索。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.shared_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.shared_route",
                                "text": "确认这串钥匙究竟对应哪条隐秘通道",
                                "beat_id": "beat.lobby_shared_route",
                            }
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房里堆着未整理的账册。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间",
                        "summary": "潮湿台阶向黑暗地下延伸。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.shared_key",
                        "title": "共用钥匙串",
                        "text": "钥匙串同时刻着账房和地下门洞的旧编号。",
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
            "action_text": "我核对钥匙串的旧编号，发现它同时指向账房和地下入口。",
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

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    completed_objective = next(
        objective
        for objective in keeper_state["canonical_projection"]["objectives"]
        if objective["objective_id"] == "objective.lobby.shared_route"
    )
    assert completed_objective["status"] == "completed"
    assert completed_objective["triggered_gate_refs"] == ["scene.office"]
    assert completed_objective["triggered_beat_refs"] == []
    assert completed_objective["linked_next_beat_refs"] == []
    assert completed_objective["next_beat_attribution_mode"] is None

    assert keeper_state["canonical_projection"]["beat_owned_fallbacks"] == []
    assert keeper_state["canonical_projection"]["scene_gate_owned_residuals"] == []

    unresolved_residual = next(
        residual
        for residual in keeper_state["canonical_projection"]["unresolved_residuals"]
        if residual["unresolved_mode"] == "mixed_scene_gate_beat_overlap"
    )
    assert unresolved_residual["source_beat_ids"] == ["beat.lobby_shared_route"]
    assert unresolved_residual["residual_beat_refs"] == ["beat.ambiguous_route_followup"]
    assert unresolved_residual["residual_gate_refs"] == []
    assert unresolved_residual["unresolved_scope"] == "beat_follow_up"

    unresolved_runtime = next(
        runtime
        for runtime in snapshot_state["canonical_state"]["unresolved_residual_runtime"].values()
        if runtime["unresolved_mode"] == "mixed_scene_gate_beat_overlap"
    )
    assert unresolved_runtime["source_beat_ids"] == ["beat.lobby_shared_route"]
    assert unresolved_runtime["residual_beat_refs"] == ["beat.ambiguous_route_followup"]
    assert unresolved_runtime["residual_gate_refs"] == []
    assert unresolved_runtime["unresolved_scope"] == "beat_follow_up"
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"] == {}
    assert snapshot_state["canonical_state"]["scene_gate_owned_residual_runtime"] == {}


def test_authoritative_action_distributes_multi_objective_consequence_refs_by_objective(
    client: TestClient,
) -> None:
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
                        "summary": "前厅里散着潮湿脚印和一串备用钥匙。",
                        "phase": "setup",
                        "revealed": True,
                        "linked_clue_ids": ["clue.master_key"],
                        "scene_objectives": [
                            {
                                "objective_id": "objective.lobby.observe_keeper",
                                "text": "确认老板是否在刻意拦住账房方向",
                                "beat_id": "beat.lobby_split",
                            },
                            {
                                "objective_id": "objective.lobby.find_cellar_path",
                                "text": "确认钥匙是否对应地下入口",
                                "beat_id": "beat.lobby_split",
                            },
                        ],
                    },
                    {
                        "scene_id": "scene.office",
                        "title": "旅店账房",
                        "summary": "账房桌上摊着一叠发黄账页。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                    {
                        "scene_id": "scene.cellar",
                        "title": "地下储物间入口",
                        "summary": "潮湿楼梯通向封死一半的地下门洞。",
                        "phase": "investigation",
                        "revealed": False,
                    },
                ],
                clues=[
                    {
                        "clue_id": "clue.master_key",
                        "title": "备用钥匙串",
                        "text": "钥匙圈上同时挂着账房和地下储物间的标记。",
                        "visibility_scope": "kp_only",
                    }
                ],
                beats=[
                    {
                        "beat_id": "beat.lobby_split",
                        "title": "确认前厅双线索",
                        "start_unlocked": True,
                        "next_beats": ["beat.lobby_followup"],
                        "complete_conditions": {
                            "clue_discovered": {"clue_id": "clue.master_key"}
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
                            },
                            {
                                "reveal_scenes": [{"scene_id": "scene.cellar"}],
                                "unlock_beat_ids": ["beat.cellar_entry"],
                                "mark_scene_objectives_complete": [
                                    {
                                        "objective_id": "objective.lobby.find_cellar_path",
                                        "scene_id": "scene.lobby",
                                    }
                                ],
                            },
                        ],
                    },
                    {
                        "beat_id": "beat.office_records",
                        "title": "进入账房继续调查",
                    },
                    {
                        "beat_id": "beat.cellar_entry",
                        "title": "确认地下入口是否可进入",
                    },
                    {
                        "beat_id": "beat.lobby_followup",
                        "title": "沿前厅痕迹继续推进",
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
            "action_text": "我拿起备用钥匙，对照前厅脚印确认账房和地下入口都被人动过。",
            "structured_action": {"type": "inspect_lobby_keys"},
            "effects": {
                "clue_state_effects": [
                    {
                        "clue_id": "clue.master_key",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "inspect_lobby_keys",
                    }
                ]
            },
        },
    )
    assert action_response.status_code == 202

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    snapshot_state = _get_snapshot(client, session_id)

    objective_by_id = {
        objective["objective_id"]: objective
        for objective in keeper_state["canonical_projection"]["objectives"]
    }
    assert objective_by_id["objective.lobby.observe_keeper"]["status"] == "completed"
    assert objective_by_id["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert objective_by_id["objective.lobby.observe_keeper"]["triggered_gate_refs"] == ["scene.office"]
    assert objective_by_id["objective.lobby.observe_keeper"]["triggered_beat_refs"] == ["beat.office_records"]
    assert objective_by_id["objective.lobby.observe_keeper"]["linked_next_beat_refs"] == []
    assert objective_by_id["objective.lobby.observe_keeper"]["next_beat_attribution_mode"] is None

    assert objective_by_id["objective.lobby.find_cellar_path"]["status"] == "completed"
    assert objective_by_id["objective.lobby.find_cellar_path"]["attribution_mode"] == "objective_scoped"
    assert objective_by_id["objective.lobby.find_cellar_path"]["triggered_gate_refs"] == ["scene.cellar"]
    assert objective_by_id["objective.lobby.find_cellar_path"]["triggered_beat_refs"] == ["beat.cellar_entry"]
    assert objective_by_id["objective.lobby.find_cellar_path"]["linked_next_beat_refs"] == []
    assert objective_by_id["objective.lobby.find_cellar_path"]["next_beat_attribution_mode"] is None

    beat_owned_fallback = next(
        fallback
        for fallback in keeper_state["canonical_projection"]["beat_owned_fallbacks"]
        if fallback["source_beat_id"] == "beat.lobby_split"
    )
    assert beat_owned_fallback["follow_up_beat_refs"] == ["beat.lobby_followup"]
    assert beat_owned_fallback["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.lobby_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "shared_owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert beat_owned_fallback["ownership_mode"] == "shared_default_next_beat_progression"

    snapshot_objectives = snapshot_state["canonical_state"]["objective_runtime"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["attribution_mode"] == "objective_scoped"
    assert snapshot_objectives["objective.lobby.observe_keeper"]["triggered_gate_refs"] == ["scene.office"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["triggered_beat_refs"] == ["beat.office_records"]
    assert snapshot_objectives["objective.lobby.observe_keeper"]["linked_next_beat_refs"] == []
    assert snapshot_objectives["objective.lobby.observe_keeper"]["next_beat_attribution_mode"] is None
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["attribution_mode"] == "objective_scoped"
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["triggered_gate_refs"] == ["scene.cellar"]
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["triggered_beat_refs"] == ["beat.cellar_entry"]
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["linked_next_beat_refs"] == []
    assert snapshot_objectives["objective.lobby.find_cellar_path"]["next_beat_attribution_mode"] is None
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["follow_up_beat_refs"] == ["beat.lobby_followup"]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["normalized_source_refs"] == [
        {
            "source_ref_id": "beat.lobby_followup",
            "source_ref_kind": "beat_ref",
            "source_ref_origin": "beat_owned_follow_up",
            "target_kind": "beat",
            "ownership_status": "shared_owned",
            "visibility_hint": "target_unknown",
        }
    ]
    assert snapshot_state["canonical_state"]["beat_owned_fallback_runtime"]["beat.lobby_split"]["ownership_mode"] == "shared_default_next_beat_progression"

    followup_runtime = next(
        beat
        for beat in keeper_state["canonical_projection"]["beats"]
        if beat["beat_id"] == "beat.lobby_followup"
    )
    assert followup_runtime["status"] in {"current", "unlocked"}


def test_investigator_still_sees_non_review_human_authoritative_outcome_after_metadata_filtering(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="human-visibility-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "clue_id": "clue.floor_trace",
                        "title": "地板灰痕",
                        "text": "地板上的灰痕指向旅店走廊深处。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我检查地板灰痕并收起一枚破损徽章。",
            "structured_action": {
                "type": "investigate_floor",
                "required_handoff_topic": "term:spot_hidden",
            },
            "effects": {
                "scene_transitions": [
                    {
                        "title": "旅店走廊",
                        "summary": "调查员沿着灰痕推进到旅店走廊。",
                        "phase": "investigation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉提升"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.floor_trace",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "discovered_via": "investigate_floor",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "san_delta": -1}],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["破损徽章"]}
                ],
                "status_effects": [
                    {"actor_id": "investigator-1", "add_status_effects": ["紧张"]}
                ],
            },
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()
    authoritative_payload = action_payload["authoritative_action"]
    event_payload = action_payload["authoritative_event"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    investigator_two_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    snapshot_state = client.get(f"/sessions/{session_id}/snapshot").json()

    keeper_action = next(
        action
        for action in keeper_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_action = next(
        action
        for action in investigator_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_event = next(
        event
        for event in investigator_state["visible_events"]
        if event["event_id"] == event_payload["event_id"]
    )

    assert keeper_action["source_type"] == "human_player"
    assert keeper_action["review_id"] is None
    assert keeper_action["draft_id"] is None

    assert investigator_state["visible_draft_actions"] == []
    assert investigator_state["visible_reviewed_actions"] == []
    assert investigator_action["action_id"] == authoritative_payload["action_id"]
    assert investigator_action["source_type"] == "human_player"
    assert investigator_action["text"] == "我检查地板灰痕并收起一枚破损徽章。"
    assert investigator_action["review_id"] is None
    assert investigator_action["draft_id"] is None
    assert investigator_action["execution_summary"] is not None
    assert investigator_event["text"] == "我检查地板灰痕并收起一枚破损徽章。"
    assert investigator_event["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert investigator_event["structured_payload"]["source_type"] == "human_player"
    assert investigator_event["structured_payload"]["effects"]["inventory_effects"][0]["add_items"] == ["破损徽章"]
    assert investigator_state["current_scene"]["title"] == "旅店走廊"
    assert investigator_state["own_character_state"]["inventory"] == ["破损徽章"]
    assert investigator_state["scenario"]["clues"][0]["clue_id"] == "clue.floor_trace"
    assert investigator_state["scenario"]["clues"][0]["status"] == "private_to_actor"
    assert investigator_state["canonical_projection"]["clues"][0]["owner_actor_ids"] == ["investigator-1"]
    assert investigator_state["canonical_projection"]["clues"][0]["visible_to"] == ["investigator-1"]
    assert investigator_two_state["canonical_projection"]["clues"] == []

    assert snapshot_state["authoritative_actions"][-1]["action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["authoritative_actions"][-1]["source_type"] == "human_player"
    assert snapshot_state["authoritative_actions"][-1]["review_id"] is None
    assert snapshot_state["authoritative_actions"][-1]["draft_id"] is None
    assert snapshot_state["timeline"][-1]["event_id"] == event_payload["event_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["source_type"] == "human_player"


def test_player_action_invalid_actor_returns_structured_400_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_action = _get_snapshot(client, session_id)

    invalid_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ghost-investigator",
            "action_text": "我检查现场。",
            "structured_action": {"type": "investigate_scene"},
        },
    )

    assert invalid_response.status_code == 400
    assert invalid_response.json()["detail"] == {
        "code": "player_action_invalid",
        "message": "这个人不在本局，请重新选。",
        "session_id": session_id,
        "actor_id": "ghost-investigator",
        "scope": "player_action_request",
    }
    snapshot_after_action = _get_snapshot(client, session_id)
    assert snapshot_after_action == snapshot_before_action


def test_manual_authoritative_action_executes_and_checks_scene_preconditions(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "祭坛裂痕",
                        "text": "祭坛上的裂痕像是被某种钝器反复敲击留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "主持人手动推进到祭坛密室，并公开裂痕线索。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "祭坛密室",
                        "summary": "调查员被引导进入祭坛密室。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉升级"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "祭坛裂痕",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "keeper_reveal",
                    }
                ],
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -2}],
                "visibility_effects": [
                    {
                        "target_kind": "clue",
                        "target_title": "祭坛裂痕",
                        "visibility_scope": "public",
                    }
                ],
            },
        },
    )
    assert manual_response.status_code == 202
    manual_payload = manual_response.json()

    assert manual_payload["authoritative_action"]["source_type"] == "manual_operator"
    assert manual_payload["authoritative_action"]["execution_summary"] is not None

    investigator_two = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    assert investigator_two["current_scene"]["title"] == "祭坛密室"
    assert investigator_two["scenario"]["clues"][0]["title"] == "祭坛裂痕"
    snapshot_before_failed_manual = _get_snapshot(client, session_id)

    failed_manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "再次按 setup 前提切换场景。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "二次切换",
                        "summary": "这次切换不应通过。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                    }
                ]
            },
        },
    )
    assert failed_manual_response.status_code == 400
    assert failed_manual_response.json()["detail"] == {
        "code": "manual_action_invalid",
        "message": "还不能换场景：现在是“confrontation”，要先到“setup”",
        "session_id": session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_execution",
    }
    snapshot_after_failed_manual = _get_snapshot(client, session_id)
    assert snapshot_after_failed_manual == snapshot_before_failed_manual


def test_manual_action_forbidden_returns_structured_403_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_manual = _get_snapshot(client, session_id)

    forbidden_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "investigator-2",
            "actor_id": "investigator-1",
            "actor_type": "investigator",
            "action_text": "非主持人尝试提交手动权威行动。",
            "effects": {
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -1}]
            },
        },
    )

    assert forbidden_response.status_code == 403
    assert forbidden_response.json()["detail"] == {
        "code": "manual_action_operator_not_authorized",
        "message": "只有主持人能这样做",
        "session_id": session_id,
        "actor_id": "investigator-1",
        "operator_id": "investigator-2",
        "scope": "manual_action_permission",
    }
    snapshot_after_manual = _get_snapshot(client, session_id)
    assert snapshot_after_manual == snapshot_before_manual


def test_manual_action_missing_session_returns_structured_404(
    client: TestClient,
) -> None:
    missing_session_id = "session-missing-manual-action"

    missing_response = client.post(
        f"/sessions/{missing_session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "尝试对不存在的团提交手动权威行动。",
        },
    )

    assert missing_response.status_code == 404
    assert missing_response.json()["detail"] == {
        "code": "manual_action_session_not_found",
        "message": "没有找到这个团",
        "session_id": missing_session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_session",
    }


def test_manual_action_state_conflict_returns_structured_409_without_mutating_session(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(),
            "participants": [make_participant("investigator-1", "林舟")],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]
    snapshot_before_manual = _get_snapshot(client, session_id)

    def _conflicting_save_session(session, *, expected_version, reason, language, observe_npcs: bool = False):
        raise ConflictError("本局状态版本冲突，请重新加载后再试")

    client.app.state.session_service._save_session = _conflicting_save_session

    conflict_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "模拟保存冲突的手动权威行动。",
            "effects": {
                "character_stat_effects": [{"actor_id": "investigator-1", "hp_delta": -1}]
            },
        },
    )

    assert conflict_response.status_code == 409
    assert conflict_response.json()["detail"] == {
        "code": "manual_action_state_conflict",
        "message": "本局状态版本冲突，请重新加载后再试",
        "session_id": session_id,
        "actor_id": "keeper-1",
        "operator_id": "keeper-1",
        "scope": "manual_action_state",
    }
    snapshot_after_manual = _get_snapshot(client, session_id)
    assert snapshot_after_manual == snapshot_before_manual


def test_investigator_still_sees_non_review_manual_authoritative_outcome_after_metadata_filtering(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "clue_id": "clue.altar_crack",
                        "title": "祭坛裂痕",
                        "text": "祭坛上的裂痕像是被某种钝器反复敲击留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    manual_response = client.post(
        f"/sessions/{session_id}/manual-action",
        json={
            "operator_id": "keeper-1",
            "actor_id": "keeper-1",
            "actor_type": "keeper",
            "action_text": "主持人手动推进到祭坛密室，并公开裂痕线索。",
            "structured_action": {"type": "manual_scene_push"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "祭坛密室",
                        "summary": "调查员被引导进入祭坛密室。",
                        "phase": "confrontation",
                        "required_current_phase": "setup",
                        "consequence_tags": ["警觉升级"],
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_id": "clue.altar_crack",
                        "status": "shared_with_party",
                        "share_with_party": True,
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "keeper_reveal",
                    }
                ],
            },
        },
    )
    assert manual_response.status_code == 202
    manual_payload = manual_response.json()
    authoritative_payload = manual_payload["authoritative_action"]
    event_payload = manual_payload["authoritative_event"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()
    snapshot_state = client.get(f"/sessions/{session_id}/snapshot").json()

    keeper_action = next(
        action
        for action in keeper_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_action = next(
        action
        for action in investigator_state["visible_authoritative_actions"]
        if action["action_id"] == authoritative_payload["action_id"]
    )
    investigator_event = next(
        event
        for event in investigator_state["visible_events"]
        if event["event_id"] == event_payload["event_id"]
    )

    assert keeper_action["source_type"] == "manual_operator"
    assert keeper_action["review_id"] is None
    assert keeper_action["draft_id"] is None

    assert investigator_state["visible_draft_actions"] == []
    assert investigator_state["visible_reviewed_actions"] == []
    assert investigator_action["action_id"] == authoritative_payload["action_id"]
    assert investigator_action["source_type"] == "manual_operator"
    assert investigator_action["text"] == "主持人手动推进到祭坛密室，并公开裂痕线索。"
    assert investigator_action["review_id"] is None
    assert investigator_action["draft_id"] is None
    assert investigator_action["execution_summary"] is not None
    assert investigator_event["text"] == "主持人手动推进到祭坛密室，并公开裂痕线索。"
    assert investigator_event["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert investigator_event["structured_payload"]["source_type"] == "manual_operator"
    assert investigator_event["structured_payload"]["effects"]["clue_state_effects"][0]["status"] == "shared_with_party"
    assert investigator_event["structured_payload"]["effects"]["clue_state_effects"][0]["discovered_via"] == "keeper_reveal"
    assert investigator_state["current_scene"]["title"] == "祭坛密室"
    assert investigator_state["scenario"]["clues"][0]["clue_id"] == "clue.altar_crack"
    assert investigator_state["scenario"]["clues"][0]["status"] == "shared_with_party"

    assert snapshot_state["authoritative_actions"][-1]["action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["authoritative_actions"][-1]["source_type"] == "manual_operator"
    assert snapshot_state["authoritative_actions"][-1]["review_id"] is None
    assert snapshot_state["authoritative_actions"][-1]["draft_id"] is None
    assert snapshot_state["timeline"][-1]["event_id"] == event_payload["event_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["authoritative_action_id"] == authoritative_payload["action_id"]
    assert snapshot_state["timeline"][-1]["structured_payload"]["source_type"] == "manual_operator"


def test_rollback_after_applied_authoritative_execution_restores_prior_state(
    client: TestClient,
) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "门后抓痕",
                        "text": "门板背后的抓痕说明有什么东西曾被困在里面。",
                        "visibility_scope": "kp_only",
                    }
                ]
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
            "action_text": "我推开门并检查门后的抓痕。",
            "structured_action": {"type": "open_door"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "门后储物间",
                        "summary": "门后是狭窄的储物间。",
                        "phase": "investigation",
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "门后抓痕",
                        "status": "private_to_actor",
                        "private_to_actor_ids": ["investigator-1"],
                        "add_owner_actor_ids": ["investigator-1"],
                        "add_discovered_by": ["investigator-1"],
                        "discovered_via": "open_door",
                    }
                ],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["铁门钥匙"]}
                ],
            },
        },
    )
    assert action_response.status_code == 202
    assert action_response.json()["state_version"] == 2

    rollback_response = client.post(
        f"/sessions/{session_id}/rollback",
        json={"target_version": 1},
    )
    assert rollback_response.status_code == 200

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    assert keeper_state["current_scene"]["title"] == "开场"
    assert keeper_state["visible_authoritative_actions"] == []
    assert investigator_state["own_character_state"]["inventory"] == []
    assert investigator_state["scenario"]["clues"] == []


def test_trigger_based_clue_progression_activates_discovery_and_fail_forward(
    client: TestClient,
) -> None:
    _register_spot_hidden_rule(client, source_id="trigger-rule")
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "窗边鞋印",
                        "text": "窗边鞋印指向有人曾从外墙翻窗进入。",
                        "visibility_scope": "kp_only",
                        "discovery_triggers": [
                            {
                                "action_types": ["investigate_search"],
                                "required_topic": "term:spot_hidden",
                                "reveal_to": "party",
                                "assign_to_actor": False,
                                "discovered_via": "search_scene",
                            }
                        ],
                    },
                    {
                        "title": "暗门划痕",
                        "text": "墙上的划痕提示这里原本有一道暗门。",
                        "visibility_scope": "kp_only",
                        "core_clue_flag": True,
                        "alternate_paths": ["图书馆使用旧图纸", "询问旅店木匠"],
                        "fail_forward_text": "即使侦查失败，也能通过墙面异常磨损逐步意识到这里不对劲。",
                        "fail_forward_triggers": [
                            {
                                "action_types": ["investigate_search"],
                                "required_topic": "term:spot_hidden",
                                "fallback_status": "partially_understood",
                                "reveal_to": "actor",
                                "assign_to_actor": True,
                                "discovered_via": "search_fail_forward",
                            }
                        ],
                    },
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("investigator-2", "周岚"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    action_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "investigator-1",
            "action_text": "我在窗边和墙面反复搜索痕迹。",
            "structured_action": {"type": "investigate_search"},
            "rules_query_text": "侦察能发现隐藏线索吗",
            "deterministic_resolution_required": True,
        },
    )
    assert action_response.status_code == 202
    action_payload = action_response.json()["authoritative_action"]

    assert len(action_payload["effects"]["clue_state_effects"]) == 2
    assert any(effect["activate_fail_forward"] for effect in action_payload["effects"]["clue_state_effects"])

    investigator_one = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()
    investigator_two = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-2", "viewer_role": "investigator"},
    ).json()

    actor_one_clues = {clue["title"]: clue for clue in investigator_one["scenario"]["clues"]}
    actor_two_clues = {clue["title"]: clue for clue in investigator_two["scenario"]["clues"]}

    assert actor_one_clues["窗边鞋印"]["status"] == "shared_with_party"
    assert actor_one_clues["窗边鞋印"]["discovered_via"] == "search_scene"
    assert actor_one_clues["暗门划痕"]["status"] == "private_to_actor"
    assert actor_one_clues["暗门划痕"]["discovered_via"] == "search_fail_forward"
    assert actor_two_clues["窗边鞋印"]["status"] == "shared_with_party"
    assert "暗门划痕" not in actor_two_clues


def test_ai_draft_effects_do_not_mutate_state_before_review(client: TestClient) -> None:
    start_response = client.post(
        "/sessions/start",
        json={
            "keeper_name": "主持人",
            "scenario": make_scenario(
                clues=[
                    {
                        "title": "楼梯断痕",
                        "text": "楼梯扶手上的断痕像是某人匆忙下楼时留下的。",
                        "visibility_scope": "kp_only",
                    }
                ]
            ),
            "participants": [
                make_participant("investigator-1", "林舟"),
                make_participant("ai-1", "测试调查员", kind="ai"),
            ],
        },
    )
    assert start_response.status_code == 201
    session_id = start_response.json()["session_id"]

    draft_response = client.post(
        f"/sessions/{session_id}/player-action",
        json={
            "actor_id": "ai-1",
            "action_text": "我建议直接冲下楼梯并夺走线索。",
            "structured_action": {"type": "risky_suggestion"},
            "effects": {
                "scene_transitions": [
                    {
                        "title": "一楼楼梯口",
                        "summary": "草稿不应直接推动场景。",
                        "phase": "investigation",
                    }
                ],
                "clue_state_effects": [
                    {
                        "clue_title": "楼梯断痕",
                        "status": "shared_with_party",
                        "share_with_party": True,
                    }
                ],
                "inventory_effects": [
                    {"actor_id": "investigator-1", "add_items": ["不应出现的线索卡"]}
                ],
            },
        },
    )
    assert draft_response.status_code == 202
    draft_payload = draft_response.json()["draft_action"]
    assert draft_payload["review_status"] == "pending"
    assert draft_payload["effects"]["scene_transitions"]

    keeper_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_role": "keeper"},
    ).json()
    investigator_state = client.get(
        f"/sessions/{session_id}/state",
        params={"viewer_id": "investigator-1", "viewer_role": "investigator"},
    ).json()

    assert keeper_state["current_scene"]["title"] == "开场"
    assert keeper_state["visible_authoritative_actions"] == []
    assert investigator_state["own_character_state"]["inventory"] == []
    assert investigator_state["scenario"]["clues"] == []
